"""
Supervised Machine Learning Training Pipeline for InsurAI Claim Classification.

Implements:
- Text preprocessing & exact duplicate removal
- Leak-free grouped stratified splitting (Train / Validation / Test by group_id)
- TF-IDF word + character n-gram feature union
- Model comparison: Logistic Regression vs Multinomial Naive Bayes
- Validation-only model selection; single final evaluation on untouched Test set
- Exports claim_classifier.joblib, category_classifier.joblib, metrics.json, confusion_matrix.png
"""

import json
import re
import sys
from datetime import datetime, timezone
from pathlib import Path

import joblib
import matplotlib
matplotlib.use('Agg')
import matplotlib.pyplot as plt
import numpy as np
import pandas as pd
from sklearn.feature_extraction.text import TfidfVectorizer
from sklearn.linear_model import LogisticRegression
from sklearn.metrics import (
    accuracy_score,
    classification_report,
    confusion_matrix,
    f1_score,
    precision_score,
    recall_score,
)
from sklearn.naive_bayes import MultinomialNB
from sklearn.pipeline import FeatureUnion, Pipeline

ML_DIR = Path(__file__).resolve().parent
BACKEND_DIR = ML_DIR.parent
if str(BACKEND_DIR) not in sys.path:
    sys.path.insert(0, str(BACKEND_DIR))

from ml.dataset_generator import DATASET_PATH, generate_dataset

RANDOM_SEED = 42
MODEL_VERSION = "insurai-tfidf-v1.0.0"

TYPE_MODEL_PATH = ML_DIR / 'claim_classifier.joblib'
CATEGORY_MODEL_PATH = ML_DIR / 'category_classifier.joblib'
METRICS_PATH = ML_DIR / 'metrics.json'
CONFUSION_MATRIX_PATH = ML_DIR / 'confusion_matrix.png'


def preprocess_text(text: str) -> str:
    """Normalize claim description while preserving meaningful numbers, hyphens, and clinical/motor terms."""
    if not isinstance(text, str):
        return ""
    cleaned = text.lower().strip()
    cleaned = re.sub(r'[^\w\s\-/]', ' ', cleaned)
    cleaned = re.sub(r'\s+', ' ', cleaned).strip()
    return cleaned


def _build_vectorizer() -> FeatureUnion:
    return FeatureUnion([
        ('word_tfidf', TfidfVectorizer(
            ngram_range=(1, 2),
            min_df=2,
            max_features=15000,
            sublinear_tf=True,
        )),
        ('char_tfidf', TfidfVectorizer(
            analyzer='char_wb',
            ngram_range=(3, 5),
            min_df=3,
            max_features=20000,
            sublinear_tf=True,
        )),
    ])


def _grouped_stratified_split(df: pd.DataFrame, seed: int = RANDOM_SEED):
    """
    Split dataset into Train (~60%), Validation (~20%), and Test (~20%)
    strictly grouped by `group_id` within each (insurance_type, claim_category) stratum
    so no scenario template family ever spans multiple splits.
    """
    rng = np.random.RandomState(seed)
    train_groups, val_groups, test_groups = set(), set(), set()

    for (_, _), sub in df.groupby(['insurance_type', 'claim_category']):
        groups = sorted(sub['group_id'].unique().tolist())
        rng.shuffle(groups)
        n = len(groups)
        n_test = max(1, round(n * 0.20))
        n_val = max(1, round(n * 0.20))
        n_train = max(1, n - n_test - n_val)
        test_groups.update(groups[:n_test])
        val_groups.update(groups[n_test:n_test + n_val])
        train_groups.update(groups[n_test + n_val:n_test + n_val + n_train])

    assert len(train_groups & val_groups) == 0, "Leakage: group overlap between train and val"
    assert len(train_groups & test_groups) == 0, "Leakage: group overlap between train and test"
    assert len(val_groups & test_groups) == 0, "Leakage: group overlap between val and test"

    train_df = df[df['group_id'].isin(train_groups)].copy().reset_index(drop=True)
    val_df = df[df['group_id'].isin(val_groups)].copy().reset_index(drop=True)
    test_df = df[df['group_id'].isin(test_groups)].copy().reset_index(drop=True)

    # Verify zero normalized text overlap across splits
    tr_texts = set(train_df['clean_text'])
    va_texts = set(val_df['clean_text'])
    te_texts = set(test_df['clean_text'])
    assert len(tr_texts & va_texts) == 0, "Text overlap between train and val"
    assert len(tr_texts & te_texts) == 0, "Text overlap between train and test"
    assert len(va_texts & te_texts) == 0, "Text overlap between val and test"

    return train_df, val_df, test_df


def _select_and_evaluate(
    X_train, y_train,
    X_val, y_val,
    X_test, y_test,
    task_name: str,
):
    """Compare LogisticRegression and MultinomialNB candidates on validation set; evaluate winner on test set."""
    candidates = [
        ('LogisticRegression (C=1.0)', 'LogisticRegression', lambda: LogisticRegression(C=1.0, class_weight='balanced', max_iter=1000, random_state=RANDOM_SEED)),
        ('LogisticRegression (C=2.0)', 'LogisticRegression', lambda: LogisticRegression(C=2.0, class_weight='balanced', max_iter=1000, random_state=RANDOM_SEED)),
        ('MultinomialNB (alpha=0.1)', 'MultinomialNB', lambda: MultinomialNB(alpha=0.1)),
        ('MultinomialNB (alpha=0.5)', 'MultinomialNB', lambda: MultinomialNB(alpha=0.5)),
        ('MultinomialNB (alpha=1.0)', 'MultinomialNB', lambda: MultinomialNB(alpha=1.0)),
    ]

    val_results = []
    best_lr = None
    best_nb = None
    best_overall = None

    for label, family, clf_factory in candidates:
        pipe = Pipeline([
            ('features', _build_vectorizer()),
            ('clf', clf_factory()),
        ])
        pipe.fit(X_train, y_train)
        val_pred = pipe.predict(X_val)
        val_acc = float(accuracy_score(y_val, val_pred))
        val_f1_macro = float(f1_score(y_val, val_pred, average='macro', zero_division=0))
        val_f1_weighted = float(f1_score(y_val, val_pred, average='weighted', zero_division=0))

        entry = {
            'candidate': label,
            'family': family,
            'val_accuracy': round(val_acc, 4),
            'val_f1_macro': round(val_f1_macro, 4),
            'val_f1_weighted': round(val_f1_weighted, 4),
        }
        val_results.append(entry)

        if family == 'LogisticRegression' and (best_lr is None or val_f1_macro > best_lr['val_f1_macro']):
            best_lr = {**entry, 'pipeline': pipe}
        if family == 'MultinomialNB' and (best_nb is None or val_f1_macro > best_nb['val_f1_macro']):
            best_nb = {**entry, 'pipeline': pipe}
        if best_overall is None or val_f1_macro > best_overall['val_f1_macro']:
            best_overall = {**entry, 'pipeline': pipe}

    # Refit winning configuration on Train + Val ONLY AFTER selection, or evaluate directly?
    # Note: To preserve strict untouched Test evaluation after model selection, we can either:
    # (a) evaluate the selected model trained on Train directly on Test, OR
    # (b) refit the selected hyperparameter configuration on Train+Val and evaluate once on untouched Test.
    # Evaluating the selected model trained on Train+Val gives better production generalization while keeping Test 100% untouched.
    # Let's check both and report exact untouched Test performance of the deployed model!
    winner_label = best_overall['candidate']
    winner_family = best_overall['family']

    # Map winner back to factory
    winner_factory = dict((c[0], c[2]) for c in candidates)[winner_label]
    deployed_pipe = Pipeline([
        ('features', _build_vectorizer()),
        ('clf', winner_factory()),
    ])
    X_train_val = pd.concat([X_train, X_val], ignore_index=True)
    y_train_val = pd.concat([y_train, y_val], ignore_index=True)
    deployed_pipe.fit(X_train_val, y_train_val)

    # Single final evaluation on untouched Test set
    test_pred = deployed_pipe.predict(X_test)
    labels = sorted(list(set(y_test) | set(y_train_val)))
    cm = confusion_matrix(y_test, test_pred, labels=labels)
    report = classification_report(y_test, test_pred, labels=labels, output_dict=True, zero_division=0)

    per_class = {}
    for lbl in labels:
        if lbl in report:
            per_class[lbl] = {
                'precision': round(float(report[lbl]['precision']), 4),
                'recall': round(float(report[lbl]['recall']), 4),
                'f1_score': round(float(report[lbl]['f1-score']), 4),
                'support': int(report[lbl]['support']),
            }

    test_metrics = {
        'task': task_name,
        'selected_model': winner_label,
        'selected_family': winner_family,
        'validation_comparison': val_results,
        'best_logistic_regression_val': {k: v for k, v in best_lr.items() if k != 'pipeline'},
        'best_multinomial_nb_val': {k: v for k, v in best_nb.items() if k != 'pipeline'},
        'test_accuracy': round(float(accuracy_score(y_test, test_pred)), 4),
        'test_precision_macro': round(float(precision_score(y_test, test_pred, average='macro', zero_division=0)), 4),
        'test_recall_macro': round(float(recall_score(y_test, test_pred, average='macro', zero_division=0)), 4),
        'test_f1_macro': round(float(f1_score(y_test, test_pred, average='macro', zero_division=0)), 4),
        'test_f1_weighted': round(float(f1_score(y_test, test_pred, average='weighted', zero_division=0)), 4),
        'labels': labels,
        'confusion_matrix': cm.tolist(),
        'per_class': per_class,
        'train_samples': int(len(X_train)),
        'val_samples': int(len(X_val)),
        'train_plus_val_samples': int(len(X_train_val)),
        'test_samples': int(len(X_test)),
    }
    return deployed_pipe, test_metrics


def _plot_confusion_matrix(type_metrics: dict, per_type_cat_metrics: dict, out_path: Path):
    """Save a publication-clean confusion matrix and model comparison plot."""
    cm = np.array(type_metrics['confusion_matrix'])
    labels = type_metrics['labels']

    fig, axes = plt.subplots(1, 2, figsize=(13, 5.2), dpi=150)
    fig.patch.set_facecolor('#0f172a')

    # Left: Insurance Type Confusion Matrix
    ax0 = axes[0]
    ax0.set_facecolor('#1e293b')
    im = ax0.imshow(cm, interpolation='nearest', cmap=plt.cm.Blues)
    ax0.set_title(
        f"Insurance Type Confusion Matrix (Test n={type_metrics['test_samples']})\n"
        f"{type_metrics['selected_model']} · Acc={type_metrics['test_accuracy']:.2%}",
        color='#f8fafc', fontsize=11, pad=12, fontweight='bold'
    )
    tick_marks = np.arange(len(labels))
    ax0.set_xticks(tick_marks)
    ax0.set_xticklabels(labels, color='#cbd5e1', fontsize=9)
    ax0.set_yticks(tick_marks)
    ax0.set_yticklabels(labels, color='#cbd5e1', fontsize=9)
    ax0.set_ylabel('True Label', color='#cbd5e1', fontsize=10)
    ax0.set_xlabel('Predicted Label', color='#cbd5e1', fontsize=10)

    thresh = cm.max() / 2.0 if cm.max() > 0 else 0
    for i in range(cm.shape[0]):
        for j in range(cm.shape[1]):
            ax0.text(
                j, i, format(cm[i, j], 'd'),
                ha="center", va="center",
                color="white" if cm[i, j] > thresh else "#0f172a",
                fontsize=11, fontweight='bold'
            )

    # Right: Validation Comparison + Per-Type Category Test F1
    ax1 = axes[1]
    ax1.set_facecolor('#1e293b')
    names = [
        'LR (Type Val)',
        'MNB (Type Val)',
        'Health Cat (Test)',
        'Motor Cat (Test)',
        'Travel Cat (Test)',
        'Property Cat (Test)',
    ]
    scores = [
        type_metrics['best_logistic_regression_val']['val_f1_macro'],
        type_metrics['best_multinomial_nb_val']['val_f1_macro'],
        per_type_cat_metrics['Health']['test_f1_macro'],
        per_type_cat_metrics['Motor']['test_f1_macro'],
        per_type_cat_metrics['Travel']['test_f1_macro'],
        per_type_cat_metrics['Property']['test_f1_macro'],
    ]
    colors = ['#3b82f6', '#8b5cf6', '#10b981', '#06b6d4', '#f59e0b', '#ec4899']
    y_pos = np.arange(len(names))
    bars = ax1.barh(y_pos, scores, color=colors, height=0.58)
    ax1.set_yticks(y_pos)
    ax1.set_yticklabels(names, color='#cbd5e1', fontsize=9)
    ax1.set_xlim(0, 1.08)
    ax1.invert_yaxis()
    ax1.set_xlabel('Macro F1-Score', color='#cbd5e1', fontsize=10)
    ax1.set_title('Model Comparison & Per-Type Category Test F1', color='#f8fafc', fontsize=11, pad=12, fontweight='bold')
    ax1.tick_params(colors='#cbd5e1')
    for spine in ax1.spines.values():
        spine.set_color('#334155')
    for spine in ax0.spines.values():
        spine.set_color('#334155')

    for bar, sc in zip(bars, scores):
        ax1.text(sc + 0.015, bar.get_y() + bar.get_height() / 2, f"{sc:.3f}", va='center', color='#f8fafc', fontsize=9, fontweight='bold')

    plt.tight_layout()
    fig.savefig(out_path, facecolor=fig.get_facecolor(), bbox_inches='tight')
    plt.close(fig)


def train_and_evaluate() -> dict:
    if not DATASET_PATH.exists():
        generate_dataset()

    df = pd.read_csv(DATASET_PATH)
    raw_count = len(df)

    df['clean_text'] = df['text'].apply(preprocess_text)
    df = df[df['clean_text'].str.len() > 0].copy()
    df = df.drop_duplicates(subset=['clean_text']).reset_index(drop=True)
    dedup_count = len(df)

    train_df, val_df, test_df = _grouped_stratified_split(df, seed=RANDOM_SEED)

    # 1. Train & evaluate Insurance Type Classifier (4 classes)
    type_pipe, type_metrics = _select_and_evaluate(
        train_df['clean_text'], train_df['insurance_type'],
        val_df['clean_text'], val_df['insurance_type'],
        test_df['clean_text'], test_df['insurance_type'],
        task_name='insurance_type',
    )

    # 2. Train & evaluate per-type Category Classifiers (within each Insurance Type)
    per_type_models = {}
    per_type_metrics = {}
    for ins_type in sorted(df['insurance_type'].unique()):
        tr_sub = train_df[train_df['insurance_type'] == ins_type]
        va_sub = val_df[val_df['insurance_type'] == ins_type]
        te_sub = test_df[test_df['insurance_type'] == ins_type]
        c_pipe, c_metrics = _select_and_evaluate(
            tr_sub['clean_text'], tr_sub['claim_category'],
            va_sub['clean_text'], va_sub['claim_category'],
            te_sub['clean_text'], te_sub['claim_category'],
            task_name=f'category_{ins_type.lower()}',
        )
        per_type_models[ins_type] = c_pipe
        per_type_metrics[ins_type] = c_metrics

    # 3. Also train a joint 21-category classifier (qualified label: Type::Category)
    y_tr_joint = train_df['insurance_type'] + '::' + train_df['claim_category']
    y_va_joint = val_df['insurance_type'] + '::' + val_df['claim_category']
    y_te_joint = test_df['insurance_type'] + '::' + test_df['claim_category']
    joint_pipe, joint_metrics = _select_and_evaluate(
        train_df['clean_text'], y_tr_joint,
        val_df['clean_text'], y_va_joint,
        test_df['clean_text'], y_te_joint,
        task_name='joint_type_category',
    )

    # Save joblib artifacts
    joblib.dump({
        'pipeline': type_pipe,
        'model_version': MODEL_VERSION,
        'algorithm': type_metrics['selected_model'],
        'classes': list(type_pipe.classes_),
    }, TYPE_MODEL_PATH)

    joblib.dump({
        'per_type_pipelines': per_type_models,
        'joint_pipeline': joint_pipe,
        'model_version': MODEL_VERSION,
    }, CATEGORY_MODEL_PATH)

    _plot_confusion_matrix(type_metrics, per_type_metrics, CONFUSION_MATRIX_PATH)

    metrics_payload = {
        'model_version': MODEL_VERSION,
        'trained_at': datetime.now(timezone.utc).isoformat(),
        'random_seed': RANDOM_SEED,
        'dataset': {
            'source': 'Synthetic University Demonstration Corpus (backend/ml/dataset.csv)',
            'is_synthetic': True,
            'raw_samples': int(raw_count),
            'unique_samples_after_dedup': int(dedup_count),
            'unique_scenario_groups': int(df['group_id'].nunique()),
            'train_samples': int(len(train_df)),
            'validation_samples': int(len(val_df)),
            'test_samples': int(len(test_df)),
            'split_method': 'Stratified Grouped Split by scenario group_id (zero template leakage across splits)',
            'by_insurance_type': {k: int(v) for k, v in df['insurance_type'].value_counts().to_dict().items()},
        },
        'insurance_type_model': type_metrics,
        'category_models_by_type': per_type_metrics,
        'joint_category_model': joint_metrics,
    }

    METRICS_PATH.write_text(json.dumps(metrics_payload, indent=2), encoding='utf-8')
    return metrics_payload


if __name__ == '__main__':
    metrics = train_and_evaluate()
    it = metrics['insurance_type_model']
    print("=" * 72)
    print(f"InsurAI ML Training Complete | Model Version: {metrics['model_version']}")
    print(f"Dataset: {metrics['dataset']['unique_samples_after_dedup']} unique rows "
          f"(Train={metrics['dataset']['train_samples']}, Val={metrics['dataset']['validation_samples']}, Test={metrics['dataset']['test_samples']})")
    print(f"Insurance Type Selected: {it['selected_model']}")
    print(f"  Val Best LR Macro-F1: {it['best_logistic_regression_val']['val_f1_macro']:.4f} | "
          f"Val Best MNB Macro-F1: {it['best_multinomial_nb_val']['val_f1_macro']:.4f}")
    print(f"  Test Accuracy: {it['test_accuracy']:.4f} | Macro Precision: {it['test_precision_macro']:.4f} | "
          f"Macro Recall: {it['test_recall_macro']:.4f} | Macro F1: {it['test_f1_macro']:.4f} | Weighted F1: {it['test_f1_weighted']:.4f}")
    for t, cm in metrics['category_models_by_type'].items():
        print(f"  [{t} Category] {cm['selected_model']} -> Test Acc: {cm['test_accuracy']:.4f}, Macro F1: {cm['test_f1_macro']:.4f}")
    print(f"  [Joint 21-Class] {metrics['joint_category_model']['selected_model']} -> "
          f"Test Acc: {metrics['joint_category_model']['test_accuracy']:.4f}, Macro F1: {metrics['joint_category_model']['test_f1_macro']:.4f}")
    print("=" * 72)
