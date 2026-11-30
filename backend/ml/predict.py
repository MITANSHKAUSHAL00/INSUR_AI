"""
Local Supervised ML Prediction Service for InsurAI.
Loads Scikit-learn joblib models from disk regardless of working directory.
Never calls Gemini or external APIs. Never fakes model accuracy or availability.
"""

import json
import logging
from pathlib import Path
import joblib

from ml.train_model import (
    preprocess_text,
    TYPE_MODEL_PATH,
    CATEGORY_MODEL_PATH,
    METRICS_PATH,
    CONFUSION_MATRIX_PATH,
)

logger = logging.getLogger(__name__)

_type_bundle = None
_cat_bundle = None
_metrics_cache = None

LOW_CONFIDENCE_THRESHOLD = 0.55
MARGIN_THRESHOLD = 0.12


def reload_models():
    """Load or reload trained joblib artifacts from disk."""
    global _type_bundle, _cat_bundle, _metrics_cache
    _type_bundle = joblib.load(TYPE_MODEL_PATH) if TYPE_MODEL_PATH.exists() else None
    _cat_bundle = joblib.load(CATEGORY_MODEL_PATH) if CATEGORY_MODEL_PATH.exists() else None
    if METRICS_PATH.exists():
        try:
            _metrics_cache = json.loads(METRICS_PATH.read_text(encoding='utf-8'))
        except Exception:
            _metrics_cache = None
    else:
        _metrics_cache = None


def _ensure_loaded():
    if _type_bundle is None or _cat_bundle is None:
        reload_models()


def get_ml_status() -> dict:
    """Return genuine artifact availability and trained model metadata."""
    _ensure_loaded()
    metrics = get_ml_metrics() or {}
    it = metrics.get('insurance_type_model', {})
    ds = metrics.get('dataset', {})
    ready = _type_bundle is not None and _cat_bundle is not None
    return {
        'ml_ready': ready,
        'type_model_available': _type_bundle is not None,
        'category_model_available': _cat_bundle is not None,
        'metrics_available': bool(metrics),
        'confusion_matrix_available': CONFUSION_MATRIX_PATH.exists(),
        'model_version': (_type_bundle or {}).get('model_version') or metrics.get('model_version', 'unavailable'),
        'algorithm': (_type_bundle or {}).get('algorithm') or it.get('selected_model', 'unavailable'),
        'trained_at': metrics.get('trained_at'),
        'dataset_samples': ds.get('unique_samples_after_dedup', 0),
        'test_accuracy': it.get('test_accuracy'),
        'test_f1_macro': it.get('test_f1_macro'),
        'status_label': 'Local ML Ready' if ready else 'ML Model Missing',
        'note': 'Supervised TF-IDF classifier trained on synthetic demonstration corpus (separate from generative AI).',
    }


def get_ml_metrics() -> dict | None:
    """Return genuine saved evaluation metrics from metrics.json."""
    global _metrics_cache
    if _metrics_cache is None and METRICS_PATH.exists():
        try:
            _metrics_cache = json.loads(METRICS_PATH.read_text(encoding='utf-8'))
        except Exception:
            return None
    return _metrics_cache


def predict_claim(description: str, submitted_insurance_type: str = '') -> dict:
    """
    Predict insurance type and claim category from claim description text.
    Returns explicit model probability scores (NOT claim validity probability)
    plus alternative predictions and ambiguity/human-confirmation indicators.
    """
    _ensure_loaded()
    if _type_bundle is None or _cat_bundle is None:
        return {
            'available': False,
            'method': 'ml-unavailable',
            'error': 'Trained local ML artifacts not found. Run backend/ml/train_model.py.',
        }

    cleaned = preprocess_text(description)
    if not cleaned:
        return {
            'available': True,
            'method': 'local-ml-tfidf',
            'model_version': _type_bundle.get('model_version', 'unknown'),
            'predicted_insurance_type': 'Unknown',
            'type_score': 0.0,
            'predicted_category': 'Unknown',
            'category_score': 0.0,
            'type_alternatives': [],
            'category_alternatives': [],
            'ambiguous': True,
            'requires_human_confirmation': True,
            'ambiguity_reason': 'Description text is empty after preprocessing.',
        }

    # 1. Predict insurance type probabilities
    type_pipe = _type_bundle['pipeline']
    type_probs = type_pipe.predict_proba([cleaned])[0]
    type_classes = list(type_pipe.classes_)
    type_ranked = sorted(
        [{'insurance_type': cls, 'score': round(float(prob), 4)} for cls, prob in zip(type_classes, type_probs)],
        key=lambda x: x['score'],
        reverse=True,
    )
    pred_type = type_ranked[0]['insurance_type']
    type_score = type_ranked[0]['score']
    type_margin = type_score - (type_ranked[1]['score'] if len(type_ranked) > 1 else 0.0)

    # 2. Predict category within predicted type (and also within submitted type if different)
    per_type_pipes = _cat_bundle.get('per_type_pipelines', {})
    target_type = pred_type if pred_type in per_type_pipes else submitted_insurance_type

    cat_ranked = []
    pred_category = 'General'
    category_score = 0.0
    if target_type in per_type_pipes:
        c_pipe = per_type_pipes[target_type]
        c_probs = c_pipe.predict_proba([cleaned])[0]
        c_classes = list(c_pipe.classes_)
        cat_ranked = sorted(
            [{'category': cls, 'score': round(float(prob), 4)} for cls, prob in zip(c_classes, c_probs)],
            key=lambda x: x['score'],
            reverse=True,
        )
        pred_category = cat_ranked[0]['category']
        category_score = cat_ranked[0]['score']

    submitted_type_category_prediction = None
    if submitted_insurance_type and submitted_insurance_type in per_type_pipes and submitted_insurance_type != target_type:
        sc_pipe = per_type_pipes[submitted_insurance_type]
        sc_probs = sc_pipe.predict_proba([cleaned])[0]
        sc_classes = list(sc_pipe.classes_)
        sc_ranked = sorted(
            [{'category': cls, 'score': round(float(prob), 4)} for cls, prob in zip(sc_classes, sc_probs)],
            key=lambda x: x['score'],
            reverse=True,
        )
        submitted_type_category_prediction = sc_ranked[0]

    cat_margin = category_score - (cat_ranked[1]['score'] if len(cat_ranked) > 1 else 0.0)

    # Check ambiguity / low-confidence
    ambiguous = (
        type_score < LOW_CONFIDENCE_THRESHOLD
        or category_score < LOW_CONFIDENCE_THRESHOLD
        or type_margin < MARGIN_THRESHOLD
        or len(cleaned.split()) < 4
    )
    ambiguity_reasons = []
    if len(cleaned.split()) < 4:
        ambiguity_reasons.append("Very short description (< 4 words).")
    if type_score < LOW_CONFIDENCE_THRESHOLD:
        ambiguity_reasons.append(f"Low insurance-type model score ({type_score:.2%}).")
    elif type_margin < MARGIN_THRESHOLD:
        ambiguity_reasons.append(f"Close insurance-type scores ({type_ranked[0]['insurance_type']} vs {type_ranked[1]['insurance_type']}).")
    if category_score < LOW_CONFIDENCE_THRESHOLD:
        ambiguity_reasons.append(f"Low claim-category model score ({category_score:.2%}).")
    elif cat_margin < MARGIN_THRESHOLD and len(cat_ranked) > 1:
        ambiguity_reasons.append(f"Close category scores ({cat_ranked[0]['category']} vs {cat_ranked[1]['category']}).")

    return {
        'available': True,
        'method': 'local-ml-tfidf',
        'algorithm': _type_bundle.get('algorithm', 'TF-IDF Classifier'),
        'model_version': _type_bundle.get('model_version', 'unknown'),
        'predicted_insurance_type': pred_type,
        'type_score': type_score,
        'predicted_category': pred_category,
        'category_score': category_score,
        'type_alternatives': type_ranked[:4],
        'category_alternatives': cat_ranked[:4],
        'submitted_type_category_prediction': submitted_type_category_prediction,
        'ambiguous': ambiguous,
        'requires_human_confirmation': ambiguous,
        'ambiguity_reason': '; '.join(ambiguity_reasons) if ambiguity_reasons else '',
        'score_disclaimer': 'Model scores reflect supervised text-classification probabilities, not the probability that the claim is valid or covered.',
    }
