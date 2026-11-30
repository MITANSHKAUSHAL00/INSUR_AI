"""
Lightweight runtime preprocessing & artifact path definitions for InsurAI.
Intentionally uses standard-library imports only so runtime inference
never imports training dependencies (pandas / matplotlib).
"""

import re
from pathlib import Path

ML_DIR = Path(__file__).resolve().parent
BACKEND_DIR = ML_DIR.parent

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
