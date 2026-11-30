"""
Centralized deterministic engines for InsurAI:
- taxonomy: Canonical insurance types, categories, and document checklists
- validation_engine: Exact Decimal/paise validation and policy/claim input checks
- financial_engine: Deterministic multi-line payout and ledger calculator
- domain_rules: Line-of-business underwriting rules and plausibility checks
"""

from .taxonomy import (
    INSURANCE_TYPES,
    CANONICAL_CATEGORIES,
    CATEGORY_ALIASES,
    DOCUMENT_CHECKLISTS,
    normalize_category,
    is_valid_insurance_type,
    is_valid_category,
    get_document_checklist,
)
from .validation_engine import (
    ValidationError,
    to_decimal,
    to_paise,
    paise_to_decimal,
    paise_to_float,
    validate_non_negative_money,
    validate_positive_money,
    validate_percentage,
    validate_date_iso,
    validate_policy_config,
)
from .financial_engine import calculate_claim_payout, verify_calculation_invariants
from .domain_rules import evaluate_domain_rules

__all__ = [
    'INSURANCE_TYPES',
    'CANONICAL_CATEGORIES',
    'CATEGORY_ALIASES',
    'DOCUMENT_CHECKLISTS',
    'normalize_category',
    'is_valid_insurance_type',
    'is_valid_category',
    'get_document_checklist',
    'ValidationError',
    'to_decimal',
    'to_paise',
    'paise_to_decimal',
    'paise_to_float',
    'validate_non_negative_money',
    'validate_positive_money',
    'validate_percentage',
    'validate_date_iso',
    'validate_policy_config',
    'calculate_claim_payout',
    'verify_calculation_invariants',
    'evaluate_domain_rules',
]
