"""
Agent 1: Claim Classification Agent.

Uses the locally trained Scikit-learn TF-IDF supervised classifier as primary method.
Compares predicted insurance type and category against submitted values,
flags mismatches and low-confidence/ambiguous predictions for human confirmation,
and never alters the user's policy or claims that model score = claim validity.
"""

import logging
from engines.taxonomy import INSURANCE_TYPES, normalize_category
from ml.predict import predict_claim

logger = logging.getLogger(__name__)

# Explicit keyword fallback ONLY used when local ML artifacts are unavailable
FALLBACK_KEYWORDS = {
    'Health': {
        'Hospitalization': ['hospital', 'admission', 'icu', 'ward', 'inpatient', 'appendicitis'],
        'Surgery': ['surgery', 'operation', 'surgical', 'stent', 'bypass', 'arthroscopy'],
        'Outpatient': ['checkup', 'consultation', 'opd', 'outpatient', 'blood test', 'diagnostic'],
        'Dental': ['dental', 'tooth', 'teeth', 'root canal', 'extraction', 'gum'],
        'Vision': ['eye', 'vision', 'spectacles', 'cataract', 'retina', 'optometry'],
        'Prescription': ['medicine', 'prescription', 'pharmacy', 'chemist', 'tablet'],
    },
    'Motor': {
        'Accident': ['accident', 'collision', 'crash', 'bumper', 'dent', 'rollover'],
        'Theft': ['stolen', 'theft', 'missing', 'snatched'],
        'Windscreen Damage': ['windscreen', 'windshield', 'glass', 'sunroof'],
        'Natural Disaster': ['flood', 'hail', 'cyclone', 'landslide', 'storm'],
        'Third-party Liability': ['third party', 'third-party', 'pedestrian', 'mact'],
    },
    'Travel': {
        'Trip Cancellation': ['cancel', 'cancelled', 'cancellation', 'curtailment'],
        'Baggage Loss': ['baggage', 'luggage', 'suitcase', 'bag lost'],
        'Medical Emergency': ['abroad', 'overseas', 'evacuation', 'hospital'],
        'Flight Delay': ['delay', 'delayed', 'layover', 'stranded'],
        'Passport Loss': ['passport', 'embassy', 'consulate'],
    },
    'Property': {
        'Fire Damage': ['fire', 'burn', 'smoke', 'short circuit', 'blaze'],
        'Flood Damage': ['flood', 'water', 'pipe burst', 'seepage', 'waterlogging'],
        'Theft': ['burglary', 'stolen', 'break-in', 'shutter'],
        'Structural Damage': ['structural', 'foundation', 'column', 'collapse', 'crack'],
        'Natural Disaster': ['cyclone', 'earthquake', 'hailstorm', 'landslide', 'lightning'],
    },
}


class ClassificationAgent:
    """Classifies claims using the locally trained supervised ML model."""

    def analyze(self, claim_data: dict) -> dict:
        description = str(claim_data.get('description') or '').strip()
        submitted_type = str(claim_data.get('insurance_type') or '').strip()
        submitted_cat_raw = str(claim_data.get('claim_category') or '').strip()
        submitted_cat = normalize_category(submitted_type, submitted_cat_raw) or submitted_cat_raw

        logger.info(f"[ClassificationAgent] Classifying claim (submitted: {submitted_type} / {submitted_cat})")

        if submitted_type not in INSURANCE_TYPES:
            return {
                'status': 'error',
                'classification_method': 'validation-error',
                'model_version': 'none',
                'predicted_insurance_type': 'Unknown',
                'predicted_category': 'Unknown',
                'classified_type': 'Unknown',
                'classified_category': 'Unknown',
                'type_model_score': 0.0,
                'category_model_score': 0.0,
                'confidence': 0.0,
                'submitted_insurance_type': submitted_type,
                'submitted_category': submitted_cat_raw,
                'type_agreement': False,
                'category_confirmed': False,
                'mismatch_flags': [f"Unsupported insurance type '{submitted_type}'."],
                'requires_human_confirmation': True,
                'reasoning': f"Invalid insurance type '{submitted_type}'.",
                'type_valid': False,
            }

        ml_pred = predict_claim(description, submitted_insurance_type=submitted_type)

        if ml_pred.get('available'):
            pred_type = ml_pred['predicted_insurance_type']
            pred_cat = ml_pred['predicted_category']
            type_score = float(ml_pred['type_score'])
            cat_score = float(ml_pred['category_score'])

            type_agreement = (pred_type.lower() == submitted_type.lower())
            # When type matches, compare predicted category against normalized submitted category
            effective_pred_cat = pred_cat
            if not type_agreement and ml_pred.get('submitted_type_category_prediction'):
                alt_cat = ml_pred['submitted_type_category_prediction']['category']
            else:
                alt_cat = pred_cat

            cat_agreement = type_agreement and (pred_cat.lower() == submitted_cat.lower())
            mismatch_flags = []
            if not type_agreement:
                mismatch_flags.append(
                    f"Insurance type mismatch: Submitted '{submitted_type}', but local ML model predicted '{pred_type}' (score: {type_score:.1%})."
                )
            if type_agreement and not cat_agreement:
                mismatch_flags.append(
                    f"Claim category mismatch: Submitted '{submitted_cat_raw}', but local ML model predicted '{pred_cat}' (score: {cat_score:.1%})."
                )
            if ml_pred.get('requires_human_confirmation'):
                mismatch_flags.append(
                    f"Human confirmation requested: {ml_pred.get('ambiguity_reason') or 'Low/close classifier probability.'}"
                )

            return {
                'status': 'success',
                'classification_method': 'local-ml-tfidf',
                'method': 'local-ml-tfidf',
                'algorithm': ml_pred.get('algorithm', 'Scikit-learn TF-IDF'),
                'model_version': ml_pred.get('model_version', 'unknown'),
                'predicted_insurance_type': pred_type,
                'predicted_category': effective_pred_cat,
                'classified_type': pred_type,
                'classified_category': effective_pred_cat,
                'type_model_score': type_score,
                'category_model_score': cat_score,
                'confidence': round(min(type_score, cat_score), 4),
                'submitted_insurance_type': submitted_type,
                'submitted_category': submitted_cat_raw,
                'normalized_submitted_category': submitted_cat,
                'type_agreement': type_agreement,
                'category_confirmed': cat_agreement,
                'agreement_status': 'MATCH' if (type_agreement and cat_agreement) else 'MISMATCH',
                'mismatch_flags': mismatch_flags,
                'type_alternatives': ml_pred.get('type_alternatives', []),
                'category_alternatives': ml_pred.get('category_alternatives', []),
                'submitted_type_category_prediction': ml_pred.get('submitted_type_category_prediction'),
                'ambiguous': bool(ml_pred.get('ambiguous', False)),
                'requires_human_confirmation': bool(ml_pred.get('requires_human_confirmation', False) or not type_agreement),
                'score_disclaimer': ml_pred.get('score_disclaimer'),
                'reasoning': (
                    f"Local ML ({ml_pred.get('algorithm')}) predicted {pred_type} ({type_score:.1%}) / "
                    f"{pred_cat} ({cat_score:.1%}). "
                    + ("; ".join(mismatch_flags) if mismatch_flags else "Matches submitted classification.")
                ),
                'type_valid': True,
            }

        # Explicit fallback ONLY if local joblib model artifacts are missing
        kw_cat, matched_kw = self._keyword_fallback(description.lower(), submitted_type)
        cat_match = bool(kw_cat and kw_cat.lower() == submitted_cat.lower())
        return {
            'status': 'warning',
            'classification_method': 'keyword-fallback-ml-unavailable',
            'method': 'keyword-fallback-ml-unavailable',
            'model_version': 'ml-unavailable',
            'ml_unavailable': True,
            'predicted_insurance_type': submitted_type,
            'predicted_category': kw_cat or submitted_cat,
            'classified_type': submitted_type,
            'classified_category': kw_cat or submitted_cat,
            'type_model_score': 0.0,
            'category_model_score': 0.0,
            'confidence': 0.0,
            'submitted_insurance_type': submitted_type,
            'submitted_category': submitted_cat_raw,
            'type_agreement': True,
            'category_confirmed': cat_match,
            'mismatch_flags': ["Local trained ML model unavailable; explicit keyword fallback used. Human confirmation required."],
            'type_alternatives': [],
            'category_alternatives': [],
            'ambiguous': True,
            'requires_human_confirmation': True,
            'score_disclaimer': 'ML model missing; fallback heuristic has no statistical probability.',
            'reasoning': f"Local ML model missing. Explicit keyword fallback matched {matched_kw} -> '{kw_cat}'.",
            'type_valid': True,
        }

    def _keyword_fallback(self, desc: str, ins_type: str) -> tuple[str, list]:
        cats = FALLBACK_KEYWORDS.get(ins_type, {})
        best_cat = ''
        best_hits = []
        for cat, kws in cats.items():
            hits = [k for k in kws if k in desc]
            if len(hits) > len(best_hits):
                best_hits = hits
                best_cat = cat
        return best_cat, best_hits
