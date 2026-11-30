"""
Machine Learning package for InsurAI local claim classification.
Supervised TF-IDF + Scikit-learn classifiers (not generative AI).
"""

from .predict import predict_claim, get_ml_status, get_ml_metrics, reload_models

__all__ = ['predict_claim', 'get_ml_status', 'get_ml_metrics', 'reload_models']
