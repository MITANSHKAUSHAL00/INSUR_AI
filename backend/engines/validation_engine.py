"""
Validation Engine for InsurAI.
Enforces exact Decimal/paise financial validation and rejects NaN, Infinity,
booleans, negative monetary values, invalid percentages, and invalid policy configs.
Never silently replaces invalid inputs with zero.
"""

from datetime import datetime, date
from decimal import Decimal, InvalidOperation, ROUND_HALF_UP
from typing import Any

MONEY_QUANT = Decimal('0.01')
PAISE_FACTOR = Decimal('100')


class ValidationError(ValueError):
    """Raised when financial, date, or policy configuration input fails validation."""

    def __init__(self, field: str, message: str):
        self.field = field
        self.message = message
        super().__init__(f"{field}: {message}")


def to_decimal(value: Any, field: str = 'amount') -> Decimal:
    """
    Strictly convert a numeric or string value into a finite Decimal.
    Rejects bool, None, empty string, NaN, Infinity, and malformed strings.
    """
    if isinstance(value, bool):
        raise ValidationError(field, "Boolean values are not permitted as numeric amounts.")
    if value is None:
        raise ValidationError(field, "Value is required and cannot be null.")
    if isinstance(value, str):
        cleaned = value.strip().replace(',', '')
        if not cleaned:
            raise ValidationError(field, "Numeric value cannot be blank.")
        lowered = cleaned.lower()
        if lowered in ('nan', '+nan', '-nan', 'inf', '+inf', '-inf', 'infinity', '+infinity', '-infinity'):
            raise ValidationError(field, f"Non-finite numeric value '{value}' is not permitted.")
        raw = cleaned
    elif isinstance(value, (int, float, Decimal)):
        raw = str(value)
    else:
        raise ValidationError(field, f"Unsupported numeric type '{type(value).__name__}'.")

    try:
        dec = Decimal(raw)
    except (InvalidOperation, ValueError):
        raise ValidationError(field, f"Invalid numeric value '{value}'.")

    if not dec.is_finite():
        raise ValidationError(field, f"Non-finite numeric value '{value}' is not permitted.")

    return dec.quantize(MONEY_QUANT, rounding=ROUND_HALF_UP)


def to_paise(value: Any, field: str = 'amount') -> int:
    """Convert rupee value to integer paise with exact ROUND_HALF_UP rounding."""
    dec = to_decimal(value, field=field)
    return int((dec * PAISE_FACTOR).to_integral_value(rounding=ROUND_HALF_UP))


def paise_to_decimal(paise: int) -> Decimal:
    """Convert integer paise back to 2-decimal-place Decimal rupees."""
    return (Decimal(int(paise)) / PAISE_FACTOR).quantize(MONEY_QUANT, rounding=ROUND_HALF_UP)


def paise_to_float(paise: int) -> float:
    """Convert integer paise to float rupees for JSON responses."""
    return float(paise_to_decimal(paise))


def validate_non_negative_money(value: Any, field: str = 'amount', default: Decimal | None = None) -> Decimal:
    """Validate a non-negative monetary amount. Uses default only if value is None or ''."""
    if (value is None or (isinstance(value, str) and value.strip() == '')) and default is not None:
        return default.quantize(MONEY_QUANT, rounding=ROUND_HALF_UP)
    dec = to_decimal(value, field=field)
    if dec < Decimal('0.00'):
        raise ValidationError(field, "Monetary amount cannot be negative.")
    return dec


def validate_positive_money(value: Any, field: str = 'amount', max_amount: Decimal = Decimal('100000000.00')) -> Decimal:
    """Validate a strictly positive monetary amount within permitted upper bound."""
    dec = to_decimal(value, field=field)
    if dec <= Decimal('0.00'):
        raise ValidationError(field, "Monetary amount must be greater than zero.")
    if dec > max_amount:
        raise ValidationError(field, f"Monetary amount exceeds maximum permitted limit of {max_amount}.")
    return dec


def validate_percentage(value: Any, field: str = 'percentage', default: Decimal | None = None) -> Decimal:
    """Validate a percentage between 0 and 100 inclusive."""
    if (value is None or (isinstance(value, str) and value.strip() == '')) and default is not None:
        return default.quantize(MONEY_QUANT, rounding=ROUND_HALF_UP)
    if isinstance(value, bool):
        raise ValidationError(field, "Boolean values are not permitted as percentages.")
    if isinstance(value, str):
        cleaned = value.strip()
        if not cleaned:
            if default is not None:
                return default.quantize(MONEY_QUANT, rounding=ROUND_HALF_UP)
            raise ValidationError(field, "Percentage cannot be blank.")
        raw = cleaned
    elif isinstance(value, (int, float, Decimal)):
        raw = str(value)
    else:
        raise ValidationError(field, f"Invalid percentage type '{type(value).__name__}'.")

    try:
        dec = Decimal(raw)
    except (InvalidOperation, ValueError):
        raise ValidationError(field, f"Invalid percentage '{value}'.")

    if not dec.is_finite():
        raise ValidationError(field, f"Non-finite percentage '{value}' is not permitted.")
    if dec < Decimal('0') or dec > Decimal('100'):
        raise ValidationError(field, f"Percentage must be between 0 and 100 (got {dec}).")
    return dec.quantize(MONEY_QUANT, rounding=ROUND_HALF_UP)


def validate_date_iso(date_str: Any, field: str = 'date') -> date:
    """Strictly parse a YYYY-MM-DD date string."""
    if not isinstance(date_str, str) or not date_str.strip():
        raise ValidationError(field, "Date is required in YYYY-MM-DD format.")
    try:
        return datetime.strptime(date_str.strip(), '%Y-%m-%d').date()
    except ValueError:
        raise ValidationError(field, f"Invalid date '{date_str}'. Expected YYYY-MM-DD format.")


def validate_policy_config(policy: dict) -> dict:
    """
    Validate a policy dictionary before calculation or persistence.
    Returns normalized policy metadata or raises ValidationError.
    """
    if not isinstance(policy, dict):
        raise ValidationError('policy', "Policy configuration must be a dictionary.")

    cov_limit = validate_non_negative_money(policy.get('coverage_limit'), 'coverage_limit')
    rem_raw = policy.get('remaining_limit', cov_limit)
    rem_limit = validate_non_negative_money(rem_raw, 'remaining_limit')
    if rem_limit > cov_limit:
        raise ValidationError('remaining_limit', "Remaining limit cannot exceed total coverage limit.")

    deductible = validate_non_negative_money(policy.get('deductible', Decimal('0.00')), 'deductible', default=Decimal('0.00'))
    co_pay = validate_percentage(policy.get('co_pay_percent', Decimal('0.00')), 'co_pay_percent', default=Decimal('0.00'))

    waiting_raw = policy.get('waiting_period_days', 0)
    if isinstance(waiting_raw, bool):
        raise ValidationError('waiting_period_days', "Boolean not allowed for waiting_period_days.")
    try:
        waiting_days = int(waiting_raw)
    except (ValueError, TypeError):
        raise ValidationError('waiting_period_days', "waiting_period_days must be an integer.")
    if waiting_days < 0:
        raise ValidationError('waiting_period_days', "waiting_period_days cannot be negative.")

    eff_date = validate_date_iso(policy.get('effective_date', '2024-01-01'), 'effective_date')
    exp_date = validate_date_iso(policy.get('expiry_date', '2025-12-31'), 'expiry_date')
    if exp_date < eff_date:
        raise ValidationError('expiry_date', "Policy expiry_date cannot be earlier than effective_date.")

    sub_limits_raw = policy.get('sub_limits', {}) or {}
    if not isinstance(sub_limits_raw, dict):
        raise ValidationError('sub_limits', "sub_limits must be a mapping.")
    sub_limits = {}
    for k, v in sub_limits_raw.items():
        sub_limits[k] = validate_non_negative_money(v, f"sub_limits.{k}")

    return {
        'coverage_limit': cov_limit,
        'remaining_limit': rem_limit,
        'deductible': deductible,
        'co_pay_percent': co_pay,
        'waiting_period_days': waiting_days,
        'effective_date': eff_date,
        'expiry_date': exp_date,
        'sub_limits': sub_limits,
    }
