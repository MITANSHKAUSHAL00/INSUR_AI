"""
Centralized Deterministic Financial Calculation Engine for InsurAI.

Uses Python Decimal (ROUND_HALF_UP) and integer paise (1 INR = 100 paise)
for all monetary arithmetic. Never uses floating-point arithmetic for calculations.
Supports Health, Motor, Travel (indemnity & fixed-benefit), and Property (with
optional average clause) demonstration policies, generating a full itemized ledger.
"""

from decimal import Decimal, ROUND_HALF_UP
from typing import Any
from .validation_engine import (
    ValidationError,
    MONEY_QUANT,
    to_decimal,
    to_paise,
    paise_to_float,
    validate_non_negative_money,
    validate_percentage,
)
from .taxonomy import normalize_category

HUNDRED = Decimal('100')
ZERO = Decimal('0.00')
ONE = Decimal('1')


def _q(val: Decimal) -> Decimal:
    """Quantize Decimal to 2 decimal places using ROUND_HALF_UP."""
    return val.quantize(MONEY_QUANT, rounding=ROUND_HALF_UP)


def _add_ledger_step(
    ledger: list,
    step: int,
    item: str,
    amount: Decimal,
    entry_type: str,
    formula: str,
    clause: str,
    explanation: str,
    running_total: Decimal | None = None,
):
    """Append a structured audit-ready entry to the calculation ledger."""
    amt_q = _q(amount)
    entry = {
        'step': step,
        'item': item,
        'amount': float(amt_q),
        'amount_paise': int((amt_q * HUNDRED).to_integral_value(rounding=ROUND_HALF_UP)),
        'type': entry_type,
        'formula': formula,
        'clause': clause,
        'explanation': explanation,
    }
    if running_total is not None:
        rt_q = _q(running_total)
        entry['running_total'] = float(rt_q)
        entry['running_total_paise'] = int((rt_q * HUNDRED).to_integral_value(rounding=ROUND_HALF_UP))
    ledger.append(entry)


def _opt_non_neg(data: dict, key: str) -> Decimal | None:
    """Return validated non-negative Decimal if key is present and non-blank, else None."""
    if key not in data or data[key] is None or (isinstance(data[key], str) and data[key].strip() == ''):
        return None
    return validate_non_negative_money(data[key], field=key)


def _opt_pct(data: dict, key: str) -> Decimal | None:
    """Return validated percentage Decimal if key is present and non-blank, else None."""
    if key not in data or data[key] is None or (isinstance(data[key], str) and data[key].strip() == ''):
        return None
    return validate_percentage(data[key], field=key)


def verify_calculation_invariants(result: dict, policy_terms: dict) -> list[str]:
    """
    Verify mandatory mathematical invariants on a financial engine output.
    Returns a list of violation messages (empty if all invariants hold).
    """
    violations = []
    payout = to_decimal(result.get('estimated_payout', 0), 'estimated_payout')
    payout_paise = int(result.get('estimated_payout_paise', 0))
    eligible_loss = to_decimal(result.get('applicable_eligible_loss', 0), 'applicable_eligible_loss')
    rem_cov = to_decimal(policy_terms.get('remaining_limit', 0), 'remaining_limit')
    deductible = to_decimal(result.get('deductible', 0), 'deductible')
    co_pay = validate_percentage(result.get('co_pay_percent', 0), 'co_pay_percent')

    if payout < ZERO or payout_paise < 0:
        violations.append(f"Estimated payout cannot be negative (got {payout}).")
    if payout != Decimal(payout_paise) / HUNDRED:
        violations.append(f"Rupee payout ({payout}) does not match paise representation ({payout_paise}).")
    if payout > eligible_loss:
        violations.append(f"Estimated payout ({payout}) exceeds applicable eligible loss ({eligible_loss}).")
    if payout > rem_cov:
        violations.append(f"Estimated payout ({payout}) exceeds remaining coverage ({rem_cov}).")
    if rem_cov < ZERO:
        violations.append(f"Remaining coverage cannot be negative (got {rem_cov}).")
    if deductible < ZERO:
        violations.append(f"Deductible cannot be negative (got {deductible}).")
    if co_pay < Decimal('0') or co_pay > HUNDRED:
        violations.append(f"Co-payment must be between 0% and 100% (got {co_pay}%).")
    if not result.get('ledger'):
        violations.append("Calculation must produce a non-empty itemized ledger.")

    return violations


def calculate_claim_payout(claim_data: dict, policy_result: dict | None = None) -> dict:
    """
    Calculate deterministic claim payout from structured claim inputs and policy terms.

    Raises ValidationError on invalid numeric, percentage, or valuation inputs.
    Never trusts user-entered estimated_payout.
    """
    policy_result = policy_result or {}
    details = dict(claim_data.get('claim_details') or {})
    # Allow top-level fields to override or supplement claim_details cleanly
    for k in (
        'room_charges', 'hospital_days', 'room_rent_limit_per_day',
        'surgery_expenses', 'doctor_charges', 'pharmacy_expenses',
        'diagnostic_charges', 'icu_expenses', 'non_covered_expenses',
        'proportionate_room_deduction', 'treatment_sublimit',
        'idv', 'repair_estimate', 'parts_cost', 'labour_charges',
        'parts_depreciation_percent', 'part_depreciation_breakdown',
        'compulsory_deductible', 'voluntary_deductible', 'salvage_value',
        'loss_type', 'total_loss_threshold_percent',
        'original_booking_amount', 'flight_expenses', 'hotel_expenses',
        'other_eligible_expenses', 'refunds_received', 'refunds_pending',
        'other_reimbursements', 'airline_refund_status', 'baggage_expenses',
        'medical_expenses', 'flight_delay_hours', 'fixed_benefit_mode',
        'repair_or_replacement_cost', 'insured_property_value',
        'actual_property_value', 'average_clause_enabled',
        'depreciation_percent', 'damage_category',
    ):
        if k in claim_data and claim_data[k] is not None and claim_data[k] != '':
            details[k] = claim_data[k]

    insurance_type = str(claim_data.get('insurance_type') or 'Health').strip()
    raw_cat = str(claim_data.get('claim_category') or '').strip()
    claim_category = normalize_category(insurance_type, raw_cat) or raw_cat

    # Validate claimed_amount & supported_amount strictly
    claimed_amount = validate_non_negative_money(claim_data.get('claimed_amount', ZERO), 'claimed_amount')
    supp_raw = claim_data.get('supported_amount')
    if supp_raw is not None and str(supp_raw).strip() != '':
        supported_amount = validate_non_negative_money(supp_raw, 'supported_amount')
        if supported_amount > claimed_amount and claimed_amount > ZERO:
            raise ValidationError(
                'supported_amount',
                f"Substantiated amount ({supported_amount}) cannot exceed total claimed amount ({claimed_amount})."
            )
    else:
        supported_amount = claimed_amount

    # Extract policy terms (validate strictly when policy is present)
    policy_found = bool(policy_result.get('policy_found', False))
    is_covered = bool(policy_result.get('is_covered', False))
    coverage_outcome = str(policy_result.get('coverage_outcome') or 'NEEDS MORE INFORMATION')
    policy_conditions = dict(policy_result.get('conditions') or {})

    cov_limit = validate_non_negative_money(
        policy_result.get('coverage_limit', ZERO), 'coverage_limit', default=ZERO
    )
    rem_limit = validate_non_negative_money(
        policy_result.get('remaining_limit', cov_limit), 'remaining_limit', default=ZERO
    )
    if cov_limit > ZERO and rem_limit > cov_limit:
        raise ValidationError('remaining_limit', "Remaining coverage limit cannot exceed total coverage limit.")

    sub_limit_raw = policy_result.get('sub_limit_for_category')
    if sub_limit_raw is None:
        sub_limits_map = policy_result.get('sub_limits') or {}
        sub_limit_raw = sub_limits_map.get(claim_category, sub_limits_map.get(raw_cat, cov_limit))
    sub_limit = validate_non_negative_money(sub_limit_raw, 'sub_limit', default=cov_limit)
    if sub_limit == ZERO and cov_limit > ZERO and not (policy_result.get('sub_limits') or {}).get(claim_category) == 0:
        # Only if sub_limit was not explicitly set to 0
        if claim_category not in (policy_result.get('sub_limits') or {}) and raw_cat not in (policy_result.get('sub_limits') or {}):
            sub_limit = cov_limit

    deductible = validate_non_negative_money(policy_result.get('deductible', ZERO), 'deductible', default=ZERO)
    co_pay_pct = validate_percentage(policy_result.get('co_pay_percent', ZERO), 'co_pay_percent', default=ZERO)

    ledger = []
    adjustments = []
    notes = []
    step_num = 1
    is_provisional = False

    # ── Handle non-covered or missing-policy claims immediately ──────────────
    if not policy_found or not is_covered or coverage_outcome == 'NOT COVERED':
        reason = policy_result.get('explanation') or 'Policy coverage not established or claim is not covered.'
        _add_ledger_step(
            ledger, step_num, 'Submitted Claimed Amount', claimed_amount, 'claimed',
            'claimed_amount', 'Submission', f"Total claimed amount submitted for {insurance_type} ({claim_category}).",
            running_total=claimed_amount
        )
        _add_ledger_step(
            ledger, step_num + 1, 'Policy Coverage Determination', ZERO, 'coverage_block',
            '0.00 (Not Covered)', policy_result.get('rule_clause_used', 'Policy Verification'),
            reason, running_total=ZERO
        )
        return {
            'status': 'success',
            'currency': 'INR',
            'calculation_mode': f"{insurance_type.lower()}_indemnity_blocked",
            'is_estimate': True,
            'is_provisional': False,
            'payout_label': 'Estimated Payable Amount (Not Covered)',
            'claimed_amount': float(claimed_amount),
            'claimed_amount_paise': to_paise(claimed_amount),
            'applicable_eligible_loss': 0.0,
            'applicable_eligible_loss_paise': 0,
            'eligible_amount': 0.0,
            'estimated_payout': 0.0,
            'estimated_payout_paise': 0,
            'deductible': float(deductible),
            'deductible_paise': to_paise(deductible),
            'deductions': float(claimed_amount),
            'co_pay_percent': float(co_pay_pct),
            'co_pay_amount': 0.0,
            'co_pay_amount_paise': 0,
            'claimant_responsibility': float(claimed_amount),
            'claimant_responsibility_paise': to_paise(claimed_amount),
            'unreimbursed_portion': float(claimed_amount),
            'remaining_limit_before': float(rem_limit),
            'remaining_limit_after_if_settled': float(rem_limit),
            'adjustments': [{'type': 'Coverage Denial', 'amount': float(claimed_amount), 'reason': reason}],
            'ledger': ledger,
            'notes': [reason],
            'findings': [f"Estimated payout: ₹0.00 — {reason}"],
            'calculation_sequence': ['Policy Eligibility Check -> Blocked (₹0.00)'],
            'disclaimer': 'Calculated under demonstration policy rules. Not a binding insurance settlement.',
        }

    # If coverage is NEEDS MORE INFORMATION (e.g., pending docs or pending refund) while policy is valid
    if coverage_outcome == 'NEEDS MORE INFORMATION':
        is_provisional = True
        notes.append("Provisional calculation pending required documentation or confirmation.")

    # ── STEP 1: Total Submitted Expenses ─────────────────────────────────────
    total_submitted = claimed_amount
    _add_ledger_step(
        ledger, step_num, 'Total Submitted Claimed Amount', total_submitted, 'claimed',
        'claimed_amount', 'Submission Schedule',
        f"Total claimed loss for {insurance_type} ({claim_category}).",
        running_total=total_submitted
    )
    step_num += 1

    # Track line-of-business eligible loss before policy sublimit / deductible / co-pay
    eligible_loss = supported_amount if supported_amount != claimed_amount else total_submitted
    confirmed_offsets = ZERO
    calc_sequence = ['1. Total Submitted Expenses']

    if supported_amount != claimed_amount:
        unsupported = _q(claimed_amount - supported_amount)
        adjustments.append({'type': 'Unsupported Expenses Removed', 'amount': float(unsupported), 'reason': 'Only substantiated expenses qualify.'})
        _add_ledger_step(
            ledger, step_num, 'Substantiated Claimed Expenses', -unsupported, 'deduction',
            f'{claimed_amount} - {unsupported} = {supported_amount}',
            'Clause 6.1: Substantiated Loss',
            'Removed unsubstantiated portion exceeding supported bills.',
            running_total=supported_amount
        )
        step_num += 1

    # ── LINE-OF-BUSINESS SPECIFIC CALCULATIONS ───────────────────────────────
    if insurance_type == 'Health':
        eligible_loss, step_num = _compute_health_eligible_loss(
            details, policy_conditions, eligible_loss, ledger, adjustments, notes, step_num, calc_sequence
        )
    elif insurance_type == 'Motor':
        eligible_loss, deductible, step_num = _compute_motor_eligible_loss(
            details, policy_conditions, claim_category, deductible, eligible_loss, ledger, adjustments, notes, step_num, calc_sequence
        )
    elif insurance_type == 'Travel':
        # Check for explicit fixed-benefit flight delay policy mode
        is_fixed_delay = bool(
            details.get('fixed_benefit_mode')
            or policy_conditions.get('fixed_benefit_delay')
        ) and claim_category == 'Flight Delay'
        if is_fixed_delay:
            return _compute_travel_fixed_delay(
                claimed_amount, details, policy_conditions, sub_limit, rem_limit, ledger, notes, step_num
            )
        eligible_loss, confirmed_offsets, prov_flag, step_num = _compute_travel_eligible_loss(
            details, policy_conditions, claim_category, eligible_loss, ledger, adjustments, notes, step_num, calc_sequence
        )
        if prov_flag:
            is_provisional = True
    elif insurance_type == 'Property':
        eligible_loss, step_num = _compute_property_eligible_loss(
            details, policy_conditions, eligible_loss, ledger, adjustments, notes, step_num, calc_sequence
        )

    eligible_loss = max(ZERO, _q(eligible_loss))

    # ── STEP 5: Category Sub-limit Cap (and Remaining Limit stage check) ─────
    sublimit_stage = policy_conditions.get('sublimit_stage', 'before_deductible')
    applicable_eligible_loss = eligible_loss

    if sublimit_stage == 'before_deductible' and sub_limit >= ZERO and eligible_loss > sub_limit:
        capped_diff = _q(eligible_loss - sub_limit)
        eligible_loss = _q(sub_limit)
        applicable_eligible_loss = eligible_loss
        adjustments.append({
            'type': 'Category Sub-limit Cap',
            'amount': float(capped_diff),
            'reason': f"Capped at category sub-limit of ₹{sub_limit:,.2f}."
        })
        _add_ledger_step(
            ledger, step_num, f'Category Sub-limit ({claim_category})', -capped_diff, 'sublimit',
            f'min({eligible_loss + capped_diff}, {sub_limit}) = {eligible_loss}',
            f'Clause 5.3: Category Sub-limit ({claim_category})',
            f"Eligible loss capped at configured sub-limit of ₹{sub_limit:,.2f}.",
            running_total=eligible_loss
        )
        step_num += 1
        calc_sequence.append('5. Category Sub-limit')

    # ── STEP 6: Policy Deductible ────────────────────────────────────────────
    deductible_applied = min(eligible_loss, deductible)
    after_deductible = _q(max(ZERO, eligible_loss - deductible))
    if deductible > ZERO:
        adjustments.append({
            'type': 'Policy Deductible',
            'amount': float(deductible_applied),
            'reason': f"Policy deductible of ₹{deductible:,.2f} applied."
        })
        _add_ledger_step(
            ledger, step_num, 'Policy Deductible', -deductible_applied, 'deductible',
            f'max(0.00, {eligible_loss} - {deductible}) = {after_deductible}',
            policy_conditions.get('clause_code', 'Policy Deductible Schedule'),
            f"Deductible of ₹{deductible:,.2f} subtracted from eligible loss.",
            running_total=after_deductible
        )
        step_num += 1
        calc_sequence.append('6. Policy Deductible')

    # ── STEP 7: Co-payment ───────────────────────────────────────────────────
    if co_pay_pct > ZERO and after_deductible > ZERO:
        insurer_ratio = (HUNDRED - co_pay_pct) / HUNDRED
        insurer_share = _q(after_deductible * insurer_ratio)
        co_pay_amount = _q(after_deductible - insurer_share)
        adjustments.append({
            'type': f'Co-payment ({co_pay_pct:.0f}%)',
            'amount': float(co_pay_amount),
            'reason': f"Claimant co-payment share at {co_pay_pct:.2f}%."
        })
        _add_ledger_step(
            ledger, step_num, f'Co-payment Share ({co_pay_pct:.0f}%)', -co_pay_amount, 'copay',
            f'{after_deductible} * (1 - {co_pay_pct}/100) = {insurer_share}',
            policy_conditions.get('clause_code', 'Policy Co-payment Clause'),
            f"Policyholder bears {co_pay_pct:.2f}% co-payment (₹{co_pay_amount:,.2f}); insurer share is ₹{insurer_share:,.2f}.",
            running_total=insurer_share
        )
        step_num += 1
        calc_sequence.append('7. Co-payment')
    else:
        insurer_share = after_deductible
        co_pay_amount = ZERO

    # Optional after-deductible sub-limit stage
    if sublimit_stage == 'after_deductible' and sub_limit >= ZERO and insurer_share > sub_limit:
        capped_diff = _q(insurer_share - sub_limit)
        insurer_share = _q(sub_limit)
        adjustments.append({
            'type': 'Category Sub-limit Cap (Post-Deductible)',
            'amount': float(capped_diff),
            'reason': f"Capped at category sub-limit of ₹{sub_limit:,.2f}."
        })
        _add_ledger_step(
            ledger, step_num, f'Category Sub-limit ({claim_category})', -capped_diff, 'sublimit',
            f'min({insurer_share + capped_diff}, {sub_limit}) = {insurer_share}',
            f'Clause 5.3: Category Sub-limit ({claim_category})',
            f"Payable amount capped at category sub-limit of ₹{sub_limit:,.2f}.",
            running_total=insurer_share
        )
        step_num += 1

    # ── STEP 8: Remaining Aggregate Coverage Cap ─────────────────────────────
    if insurer_share > rem_limit:
        limit_excess = _q(insurer_share - rem_limit)
        final_payout = _q(rem_limit)
        adjustments.append({
            'type': 'Remaining Coverage Cap',
            'amount': float(limit_excess),
            'reason': f"Capped by remaining policy coverage limit of ₹{rem_limit:,.2f}."
        })
        _add_ledger_step(
            ledger, step_num, 'Remaining Aggregate Coverage Cap', -limit_excess, 'coverage_cap',
            f'min({insurer_share}, {rem_limit}) = {final_payout}',
            'Clause 5.1: Aggregate Policy Limit',
            f"Payout capped at remaining policy balance of ₹{rem_limit:,.2f}.",
            running_total=final_payout
        )
        step_num += 1
        calc_sequence.append('8. Remaining Coverage Cap')
    else:
        final_payout = _q(insurer_share)

    # Guarantee final payout never exceeds applicable eligible loss
    final_payout = _q(min(final_payout, applicable_eligible_loss, rem_limit))
    final_payout = max(ZERO, final_payout)

    # ── STEP 9 & 10: Final Payout & Unreimbursed Portion ─────────────────────
    _add_ledger_step(
        ledger, step_num,
        'Provisional Estimated Payout' if is_provisional else 'Calculated Estimated Payout',
        final_payout, 'payout',
        f'₹{final_payout:,.2f}',
        policy_conditions.get('clause_code', 'Deterministic Financial Engine'),
        'Provisional payout subject to missing document/refund confirmation.' if is_provisional else 'Authoritative deterministic payable amount under configured policy terms.',
        running_total=final_payout
    )
    step_num += 1

    claimant_responsibility = _q(max(ZERO, total_submitted - confirmed_offsets - final_payout))
    remaining_after = _q(max(ZERO, rem_limit - final_payout))

    _add_ledger_step(
        ledger, step_num, 'Unreimbursed / Claimant Responsibility', claimant_responsibility, 'claimant_share',
        f'max(0.00, {total_submitted} - {confirmed_offsets} - {final_payout}) = {claimant_responsibility}',
        'Claimant Out-of-Pocket Summary',
        'Portion of submitted claim not reimbursed by this policy (deductibles, co-pay, non-covered items, or limit excess).',
        running_total=claimant_responsibility
    )

    findings = [
        f"Total submitted claimed amount: ₹{total_submitted:,.2f}.",
        f"Applicable eligible loss: ₹{applicable_eligible_loss:,.2f}.",
        f"Policy deductible applied: ₹{deductible_applied:,.2f}; Co-payment ({co_pay_pct:.0f}%): ₹{co_pay_amount:,.2f}.",
        f"Calculated estimated payout: ₹{final_payout:,.2f} ({'Provisional' if is_provisional else 'Deterministic'}).",
        f"Unreimbursed claimant portion: ₹{claimant_responsibility:,.2f}."
    ]
    if notes:
        findings.extend(notes)

    result = {
        'status': 'success',
        'currency': 'INR',
        'calculation_mode': f"{insurance_type.lower()}_indemnity",
        'is_estimate': True,
        'is_provisional': is_provisional,
        'payout_label': 'Provisional Estimated Payout' if is_provisional else 'Calculated Estimated Payout',
        'claimed_amount': float(total_submitted),
        'claimed_amount_paise': to_paise(total_submitted),
        'applicable_eligible_loss': float(applicable_eligible_loss),
        'applicable_eligible_loss_paise': to_paise(applicable_eligible_loss),
        'eligible_amount': float(final_payout),
        'estimated_payout': float(final_payout),
        'estimated_payout_paise': to_paise(final_payout),
        'deductible': float(deductible),
        'deductible_applied': float(deductible_applied),
        'deductible_paise': to_paise(deductible),
        'deductions': float(_q(total_submitted - final_payout)),
        'co_pay_percent': float(co_pay_pct),
        'co_pay_amount': float(co_pay_amount),
        'co_pay_amount_paise': to_paise(co_pay_amount),
        'confirmed_offsets': float(confirmed_offsets),
        'claimant_responsibility': float(claimant_responsibility),
        'claimant_responsibility_paise': to_paise(claimant_responsibility),
        'unreimbursed_portion': float(claimant_responsibility),
        'remaining_limit_before': float(rem_limit),
        'remaining_limit_after_if_settled': float(remaining_after),
        'adjustments': adjustments,
        'ledger': ledger,
        'notes': notes,
        'findings': findings,
        'calculation_sequence': calc_sequence,
        'disclaimer': 'Calculated under configured demonstration policy rules. Subject to human officer approval and settlement balance check.',
    }

    violations = verify_calculation_invariants(result, {'remaining_limit': rem_limit})
    if violations:
        raise ValidationError('financial_invariants', '; '.join(violations))

    return result


def _compute_health_eligible_loss(
    details: dict,
    policy_conditions: dict,
    base_loss: Decimal,
    ledger: list,
    adjustments: list,
    notes: list,
    step_num: int,
    calc_sequence: list,
) -> tuple[Decimal, int]:
    """Compute Health eligible expenses with room-rent limits, non-covered items, and optional proportionate deduction."""
    room_charges = _opt_non_neg(details, 'room_charges')
    surgery = _opt_non_neg(details, 'surgery_expenses')
    doctor = _opt_non_neg(details, 'doctor_charges')
    pharmacy = _opt_non_neg(details, 'pharmacy_expenses')
    diagnostic = _opt_non_neg(details, 'diagnostic_charges')
    icu = _opt_non_neg(details, 'icu_expenses')
    non_covered = _opt_non_neg(details, 'non_covered_expenses') or ZERO
    treatment_sublimit = _opt_non_neg(details, 'treatment_sublimit')

    days_raw = details.get('hospital_days')
    hospital_days = 0
    if days_raw is not None and str(days_raw).strip() != '':
        if isinstance(days_raw, bool):
            raise ValidationError('hospital_days', "Boolean not allowed for hospital_days.")
        try:
            hospital_days = int(days_raw)
        except (ValueError, TypeError):
            raise ValidationError('hospital_days', "hospital_days must be an integer.")
        if hospital_days < 0:
            raise ValidationError('hospital_days', "hospital_days cannot be negative.")

    room_limit_day = _opt_non_neg(details, 'room_rent_limit_per_day')
    if room_limit_day is None and policy_conditions.get('room_rent_limit_per_day') is not None:
        room_limit_day = validate_non_negative_money(policy_conditions['room_rent_limit_per_day'], 'room_rent_limit_per_day')

    has_itemized = any(x is not None for x in (room_charges, surgery, doctor, pharmacy, diagnostic, icu))

    if has_itemized:
        r_chg = room_charges or ZERO
        s_chg = surgery or ZERO
        d_chg = doctor or ZERO
        p_chg = pharmacy or ZERO
        diag_chg = diagnostic or ZERO
        icu_chg = icu or ZERO

        itemized_sum = _q(r_chg + s_chg + d_chg + p_chg + diag_chg + icu_chg + non_covered)
        if itemized_sum > base_loss and base_loss > ZERO:
            # Allow itemized sum to define gross if base_loss matches claimed_amount; reject impossible mismatch if negative/corrupt
            notes.append(f"Itemized medical expenses total ₹{itemized_sum:,.2f} (submitted ₹{base_loss:,.2f}).")

        current = _q(r_chg + s_chg + d_chg + p_chg + diag_chg + icu_chg)
        if non_covered > ZERO:
            adjustments.append({'type': 'Non-Covered Medical Items', 'amount': float(non_covered), 'reason': 'Excluded non-medical / consumable charges.'})
            _add_ledger_step(
                ledger, step_num, 'Non-Covered Medical Items Removed', -non_covered, 'exclusion',
                f'{itemized_sum} - {non_covered} = {current}',
                'Health Policy Consumables Exclusion',
                f"Removed ₹{non_covered:,.2f} of non-covered expenses.",
                running_total=current
            )
            step_num += 1
            calc_sequence.append('2. Remove Non-Covered Expenses')

        # Room rent daily cap
        if room_limit_day is not None and hospital_days > 0 and r_chg > ZERO:
            allowed_room = _q(room_limit_day * Decimal(hospital_days))
            if r_chg > allowed_room:
                excess_room = _q(r_chg - allowed_room)
                current = _q(current - excess_room)
                adjustments.append({
                    'type': 'Room Rent Limit Cap',
                    'amount': float(excess_room),
                    'reason': f"Room rent capped at ₹{room_limit_day:,.2f}/day × {hospital_days} day(s) = ₹{allowed_room:,.2f}."
                })
                _add_ledger_step(
                    ledger, step_num, 'Room Rent Daily Limit Cap', -excess_room, 'sublimit',
                    f'min({r_chg}, {room_limit_day} * {hospital_days}) = {allowed_room}',
                    'Health Room Rent Schedule',
                    f"Room rent reduced by ₹{excess_room:,.2f} to ₹{allowed_room:,.2f}.",
                    running_total=current
                )
                step_num += 1
                calc_sequence.append('3. Room Rent Limit')

                # Proportionate deduction ONLY when explicitly configured
                prop_enabled = bool(
                    policy_conditions.get('proportionate_room_deduction', False)
                    or details.get('proportionate_room_deduction', False)
                )
                if prop_enabled:
                    ratio = allowed_room / r_chg
                    associated = _q(s_chg + d_chg + diag_chg)
                    if associated > ZERO:
                        allowed_assoc = _q(associated * ratio)
                        prop_cut = _q(associated - allowed_assoc)
                        current = _q(max(ZERO, current - prop_cut))
                        adjustments.append({
                            'type': 'Proportionate Room Rent Deduction',
                            'amount': float(prop_cut),
                            'reason': f"Policy proportionate clause applied ({float(ratio)*100:.2f}% of associated charges)."
                        })
                        _add_ledger_step(
                            ledger, step_num, 'Proportionate Room-Rent Deduction', -prop_cut, 'proportionate',
                            f'{associated} * ({allowed_room}/{r_chg}) = {allowed_assoc}',
                            'Health Proportionate Deduction Clause',
                            'Explicitly configured proportionate room-rent deduction applied to associated charges.',
                            running_total=current
                        )
                        step_num += 1
    else:
        current = base_loss
        if non_covered > ZERO:
            cut = min(current, non_covered)
            current = _q(max(ZERO, current - cut))
            adjustments.append({'type': 'Non-Covered Expenses', 'amount': float(cut), 'reason': 'Confirmed non-covered medical charges removed.'})
            _add_ledger_step(
                ledger, step_num, 'Non-Covered Expenses Removed', -cut, 'exclusion',
                f'{base_loss} - {cut} = {current}',
                'Health Policy Exclusions',
                f"Removed ₹{cut:,.2f} of non-covered expenses.",
                running_total=current
            )
            step_num += 1
            calc_sequence.append('2. Remove Non-Covered Expenses')

        if room_charges is not None and room_limit_day is not None and hospital_days > 0 and room_charges > ZERO:
            allowed_room = _q(room_limit_day * Decimal(hospital_days))
            if room_charges > allowed_room:
                excess_room = _q(room_charges - allowed_room)
                cut = min(current, excess_room)
                current = _q(max(ZERO, current - cut))
                adjustments.append({'type': 'Room Rent Limit Cap', 'amount': float(cut), 'reason': 'Room rent exceeded daily policy limit.'})
                _add_ledger_step(
                    ledger, step_num, 'Room Rent Daily Limit Cap', -cut, 'sublimit',
                    f'min({room_charges}, {room_limit_day} * {hospital_days}) = {allowed_room}',
                    'Health Room Rent Schedule',
                    f"Excess room rent of ₹{cut:,.2f} excluded.",
                    running_total=current
                )
                step_num += 1

    if treatment_sublimit is not None and current > treatment_sublimit:
        cut = _q(current - treatment_sublimit)
        current = _q(treatment_sublimit)
        adjustments.append({'type': 'Treatment Sub-limit', 'amount': float(cut), 'reason': f"Capped at treatment sub-limit ₹{treatment_sublimit:,.2f}."})
        _add_ledger_step(
            ledger, step_num, 'Treatment-Specific Sub-limit', -cut, 'sublimit',
            f'min({current + cut}, {treatment_sublimit}) = {current}',
            'Treatment Sub-limit Clause',
            f"Capped at configured treatment limit of ₹{treatment_sublimit:,.2f}.",
            running_total=current
        )
        step_num += 1

    return current, step_num


def _compute_motor_eligible_loss(
    details: dict,
    policy_conditions: dict,
    claim_category: str,
    policy_deductible: Decimal,
    base_loss: Decimal,
    ledger: list,
    adjustments: list,
    notes: list,
    step_num: int,
    calc_sequence: list,
) -> tuple[Decimal, Decimal, int]:
    """Compute Motor eligible loss with part depreciation, labour, salvage, deductibles, and IDV total-loss."""
    loss_type = str(details.get('loss_type') or '').strip().lower()
    if not loss_type:
        if claim_category == 'Theft':
            loss_type = 'theft'
        elif claim_category == 'Windscreen Damage':
            loss_type = 'windscreen'
        else:
            loss_type = 'partial_loss'

    idv = _opt_non_neg(details, 'idv')
    parts_cost = _opt_non_neg(details, 'parts_cost')
    labour_charges = _opt_non_neg(details, 'labour_charges')
    salvage = _opt_non_neg(details, 'salvage_value') or ZERO
    dep_pct = _opt_pct(details, 'parts_depreciation_percent')
    if dep_pct is None and policy_conditions.get('default_parts_depreciation_percent') is not None:
        dep_pct = validate_percentage(policy_conditions['default_parts_depreciation_percent'], 'default_parts_depreciation_percent')

    comp_ded = _opt_non_neg(details, 'compulsory_deductible')
    vol_ded = _opt_non_neg(details, 'voluntary_deductible')
    effective_deductible = policy_deductible
    if comp_ded is not None or vol_ded is not None:
        effective_deductible = _q((comp_ded or ZERO) + (vol_ded or ZERO))

    part_breakdown = details.get('part_depreciation_breakdown')

    # Total loss or Theft IDV-based settlement
    if loss_type in ('total_loss', 'theft') and idv is not None and idv > ZERO:
        current = min(base_loss, idv) if base_loss > ZERO else idv
        if base_loss > idv:
            diff = _q(base_loss - idv)
            adjustments.append({'type': 'IDV Cap (Total Loss)', 'amount': float(diff), 'reason': f"Total loss settlement capped at IDV ₹{idv:,.2f}."})
            _add_ledger_step(
                ledger, step_num, 'Insured Declared Value (IDV) Basis', -diff, 'idv_cap',
                f'min({base_loss}, {idv}) = {current}',
                'Motor Total Loss / Theft IDV Clause',
                f"Settlement based on Insured Declared Value of ₹{idv:,.2f}.",
                running_total=current
            )
            step_num += 1
        else:
            notes.append(f"Motor {loss_type.replace('_', ' ')} evaluated against IDV ₹{idv:,.2f}.")

        if salvage > ZERO:
            sal_cut = min(current, salvage)
            current = _q(max(ZERO, current - sal_cut))
            adjustments.append({'type': 'Salvage Deduction', 'amount': float(sal_cut), 'reason': 'Salvage retention value deducted.'})
            _add_ledger_step(
                ledger, step_num, 'Salvage Value Deduction', -sal_cut, 'salvage',
                f'{current + sal_cut} - {sal_cut} = {current}',
                'Motor Salvage Clause',
                f"Deducted salvage value of ₹{sal_cut:,.2f}.",
                running_total=current
            )
            step_num += 1
        calc_sequence.append('4. IDV & Salvage')
        return current, effective_deductible, step_num

    # Itemized parts + labour calculation
    if isinstance(part_breakdown, list) and len(part_breakdown) > 0:
        eligible_parts = ZERO
        total_parts = ZERO
        for item in part_breakdown:
            c = validate_non_negative_money(item.get('cost', 0), 'part_cost')
            p_dep = validate_percentage(item.get('depreciation_percent', 0), 'part_depreciation_percent')
            total_parts = _q(total_parts + c)
            eligible_parts = _q(eligible_parts + _q(c * (HUNDRED - p_dep) / HUNDRED))
        dep_amount = _q(total_parts - eligible_parts)
        lab = labour_charges or ZERO
        current = _q(eligible_parts + lab)
        if dep_amount > ZERO:
            adjustments.append({'type': 'Part-Specific Depreciation', 'amount': float(dep_amount), 'reason': 'Itemized component depreciation applied.'})
            _add_ledger_step(
                ledger, step_num, 'Part-Specific Depreciation', -dep_amount, 'depreciation',
                f'Parts ({total_parts}) - Dep ({dep_amount}) + Labour ({lab}) = {current}',
                'Motor Part Depreciation Schedule',
                'Applied component-specific depreciation to parts; labour fully eligible.',
                running_total=current
            )
            step_num += 1
            calc_sequence.append('4. Part Depreciation')
    elif parts_cost is not None or labour_charges is not None:
        p_cost = parts_cost or ZERO
        l_cost = labour_charges or ZERO
        rate = dep_pct if dep_pct is not None else ZERO
        dep_amount = _q(p_cost * rate / HUNDRED)
        eligible_parts = _q(p_cost - dep_amount)
        current = _q(eligible_parts + l_cost)
        if dep_amount > ZERO:
            adjustments.append({'type': f'Parts Depreciation ({rate:.0f}%)', 'amount': float(dep_amount), 'reason': f"Applied {rate:.2f}% depreciation on parts ₹{p_cost:,.2f}."})
            _add_ledger_step(
                ledger, step_num, f'Parts Depreciation ({rate:.0f}%)', -dep_amount, 'depreciation',
                f'({p_cost} * (1 - {rate}/100)) + {l_cost} = {current}',
                'Motor Parts Depreciation Schedule',
                f"Eligible parts ₹{eligible_parts:,.2f} + labour ₹{l_cost:,.2f} = ₹{current:,.2f}.",
                running_total=current
            )
            step_num += 1
            calc_sequence.append('4. Parts Depreciation')
        else:
            _add_ledger_step(
                ledger, step_num, 'Parts & Labour Eligible Repair Cost', current, 'eligible_repair',
                f'{p_cost} + {l_cost} = {current}',
                'Motor Repair Schedule',
                f"Parts ₹{p_cost:,.2f} + labour ₹{l_cost:,.2f} (0% depreciation).",
                running_total=current
            )
            step_num += 1
    else:
        current = base_loss
        if dep_pct is not None and dep_pct > ZERO and bool(policy_conditions.get('apply_flat_depreciation', False)):
            dep_amount = _q(current * dep_pct / HUNDRED)
            current = _q(current - dep_amount)
            adjustments.append({'type': f'Depreciation ({dep_pct:.0f}%)', 'amount': float(dep_amount), 'reason': 'Policy flat depreciation applied.'})
            _add_ledger_step(
                ledger, step_num, f'Motor Depreciation ({dep_pct:.0f}%)', -dep_amount, 'depreciation',
                f'{base_loss} * (1 - {dep_pct}/100) = {current}',
                'Motor Depreciation Clause',
                f"Applied {dep_pct:.2f}% configured policy depreciation.",
                running_total=current
            )
            step_num += 1

    if salvage > ZERO:
        sal_cut = min(current, salvage)
        current = _q(max(ZERO, current - sal_cut))
        adjustments.append({'type': 'Salvage Deduction', 'amount': float(sal_cut), 'reason': 'Salvage value deducted.'})
        _add_ledger_step(
            ledger, step_num, 'Salvage Value Deduction', -sal_cut, 'salvage',
            f'{current + sal_cut} - {sal_cut} = {current}',
            'Motor Salvage Clause',
            f"Deducted salvage value of ₹{sal_cut:,.2f}.",
            running_total=current
        )
        step_num += 1

    return current, effective_deductible, step_num


def _compute_travel_eligible_loss(
    details: dict,
    policy_conditions: dict,
    claim_category: str,
    base_loss: Decimal,
    ledger: list,
    adjustments: list,
    notes: list,
    step_num: int,
    calc_sequence: list,
) -> tuple[Decimal, Decimal, bool, int]:
    """Compute Travel indemnity loss minus confirmed refunds/reimbursements; detect pending refunds."""
    flight_exp = _opt_non_neg(details, 'flight_expenses')
    hotel_exp = _opt_non_neg(details, 'hotel_expenses')
    other_exp = _opt_non_neg(details, 'other_eligible_expenses')
    baggage_exp = _opt_non_neg(details, 'baggage_expenses')
    medical_exp = _opt_non_neg(details, 'medical_expenses')

    has_itemized = any(x is not None for x in (flight_exp, hotel_exp, other_exp, baggage_exp, medical_exp))
    if has_itemized:
        current = _q((flight_exp or ZERO) + (hotel_exp or ZERO) + (other_exp or ZERO) + (baggage_exp or ZERO) + (medical_exp or ZERO))
    else:
        current = base_loss

    refunds_received = _opt_non_neg(details, 'refunds_received') or ZERO
    other_reimb = _opt_non_neg(details, 'other_reimbursements') or ZERO
    refunds_pending = _opt_non_neg(details, 'refunds_pending') or ZERO
    refund_status = str(details.get('airline_refund_status') or '').strip().lower()

    total_offsets = _q(refunds_received + other_reimb)
    if total_offsets > ZERO:
        offset_applied = min(current, total_offsets)
        after_offsets = _q(max(ZERO, current - total_offsets))
        adjustments.append({
            'type': 'Third-party reimbursement',
            'amount': float(offset_applied),
            'reason': f"Confirmed refunds & reimbursements of ₹{total_offsets:,.2f} deducted."
        })
        _add_ledger_step(
            ledger, step_num, 'Confirmed Refunds & Reimbursements Offset', -offset_applied, 'reimbursement_offset',
            f'max(0.00, {current} - {total_offsets}) = {after_offsets}',
            'Travel Indemnity Non-Duplication Clause',
            f"Deducted ₹{total_offsets:,.2f} in confirmed carrier refunds / third-party reimbursements.",
            running_total=after_offsets
        )
        step_num += 1
        calc_sequence.append('4. Refunds & Reimbursements Offset')
        current = after_offsets

    provisional = False
    if claim_category == 'Trip Cancellation' and (refund_status in ('pending', 'unconfirmed', 'unknown') or refunds_pending > ZERO):
        provisional = True
        notes.append(
            "Carrier refund is pending confirmation; estimated payout is provisional until final refund statement is received."
        )

    return current, total_offsets, provisional, step_num


def _compute_travel_fixed_delay(
    claimed_amount: Decimal,
    details: dict,
    policy_conditions: dict,
    sub_limit: Decimal,
    rem_limit: Decimal,
    ledger: list,
    notes: list,
    step_num: int,
) -> dict:
    """Explicitly separated fixed-benefit travel delay rule (not indemnity-based)."""
    hours_raw = details.get('flight_delay_hours', 0)
    if isinstance(hours_raw, bool):
        raise ValidationError('flight_delay_hours', "Boolean not allowed for flight_delay_hours.")
    delay_hours = to_decimal(hours_raw, 'flight_delay_hours')
    if delay_hours < Decimal('0'):
        raise ValidationError('flight_delay_hours', "flight_delay_hours cannot be negative.")

    min_hours = to_decimal(policy_conditions.get('min_delay_hours', 6), 'min_delay_hours')
    fixed_amt = validate_non_negative_money(policy_conditions.get('fixed_delay_benefit_amount', 5000), 'fixed_delay_benefit_amount')

    _add_ledger_step(
        ledger, step_num, 'Submitted Delay Expense / Claim', claimed_amount, 'claimed',
        f'{claimed_amount}', 'Submission', 'Submitted claim record for fixed-benefit delay evaluation.',
        running_total=claimed_amount
    )
    step_num += 1

    if delay_hours >= min_hours:
        eligible = min(fixed_amt, sub_limit if sub_limit > ZERO else fixed_amt, rem_limit)
        _add_ledger_step(
            ledger, step_num, 'Fixed-Benefit Flight Delay Schedule', eligible, 'payout',
            f'delay_hours ({delay_hours}) >= {min_hours}h -> min({fixed_amt}, {rem_limit}) = {eligible}',
            'Travel Fixed-Benefit Delay Clause',
            f"Fixed benefit of ₹{eligible:,.2f} triggered for {delay_hours}h delay.",
            running_total=eligible
        )
    else:
        eligible = ZERO
        _add_ledger_step(
            ledger, step_num, 'Fixed-Benefit Delay Threshold Not Met', ZERO, 'deduction',
            f'delay_hours ({delay_hours}) < {min_hours}h -> 0.00',
            'Travel Fixed-Benefit Delay Clause',
            f"Delay of {delay_hours}h is below minimum threshold of {min_hours}h.",
            running_total=ZERO
        )

    unreimbursed = _q(max(ZERO, claimed_amount - eligible))
    return {
        'status': 'success',
        'currency': 'INR',
        'calculation_mode': 'travel_fixed_benefit_delay',
        'is_estimate': True,
        'is_provisional': False,
        'payout_label': 'Fixed-Benefit Delay Payout',
        'claimed_amount': float(claimed_amount),
        'claimed_amount_paise': to_paise(claimed_amount),
        'applicable_eligible_loss': float(eligible),
        'applicable_eligible_loss_paise': to_paise(eligible),
        'eligible_amount': float(eligible),
        'estimated_payout': float(eligible),
        'estimated_payout_paise': to_paise(eligible),
        'deductible': 0.0,
        'deductible_applied': 0.0,
        'deductible_paise': 0,
        'deductions': float(unreimbursed),
        'co_pay_percent': 0.0,
        'co_pay_amount': 0.0,
        'co_pay_amount_paise': 0,
        'confirmed_offsets': 0.0,
        'claimant_responsibility': float(unreimbursed),
        'claimant_responsibility_paise': to_paise(unreimbursed),
        'unreimbursed_portion': float(unreimbursed),
        'remaining_limit_before': float(rem_limit),
        'remaining_limit_after_if_settled': float(_q(max(ZERO, rem_limit - eligible))),
        'adjustments': [],
        'ledger': ledger,
        'notes': notes + [f"Fixed-benefit delay rule applied (threshold {min_hours}h)."],
        'findings': [f"Fixed-benefit delay payout: ₹{eligible:,.2f} (delay: {delay_hours}h)."],
        'calculation_sequence': ['1. Fixed-Benefit Threshold Check -> Benefit Amount'],
        'disclaimer': 'Fixed-benefit demonstration travel rule.',
    }


def _compute_property_eligible_loss(
    details: dict,
    policy_conditions: dict,
    base_loss: Decimal,
    ledger: list,
    adjustments: list,
    notes: list,
    step_num: int,
    calc_sequence: list,
) -> tuple[Decimal, int]:
    """Compute Property eligible loss with optional Average Clause, depreciation, and salvage."""
    repair_cost = _opt_non_neg(details, 'repair_or_replacement_cost')
    current = repair_cost if repair_cost is not None else base_loss

    avg_enabled = bool(
        details.get('average_clause_enabled')
        if details.get('average_clause_enabled') is not None
        else policy_conditions.get('average_clause_enabled', False)
    )

    if avg_enabled:
        ins_raw = details.get('insured_property_value', policy_conditions.get('insured_property_value'))
        act_raw = details.get('actual_property_value', policy_conditions.get('actual_property_value'))

        if ins_raw is None or act_raw is None or str(ins_raw).strip() == '' or str(act_raw).strip() == '':
            raise ValidationError(
                'property_valuation',
                "Insured property value and actual property value at risk are required when Average Clause is enabled."
            )
        insured_val = to_decimal(ins_raw, 'insured_property_value')
        actual_val = to_decimal(act_raw, 'actual_property_value')
        if insured_val <= ZERO or actual_val <= ZERO:
            raise ValidationError(
                'property_valuation',
                "Property valuations must be strictly greater than zero when Average Clause is enabled."
            )

        ratio = min(ONE, insured_val / actual_val)
        adjusted = _q(current * ratio)
        if adjusted < current:
            underins_cut = _q(current - adjusted)
            adjustments.append({
                'type': 'Average Clause (Underinsurance)',
                'amount': float(underins_cut),
                'reason': f"Property insured for ₹{insured_val:,.2f} vs actual value ₹{actual_val:,.2f} (ratio {float(ratio):.4f})."
            })
            _add_ledger_step(
                ledger, step_num, 'Average Clause Underinsurance Adjustment', -underins_cut, 'underinsurance',
                f'{current} * min(1, {insured_val}/{actual_val}) = {adjusted}',
                'Property Average Clause',
                f"Underinsurance ratio {float(ratio)*100:.2f}% applied; eligible loss adjusted to ₹{adjusted:,.2f}.",
                running_total=adjusted
            )
            step_num += 1
            calc_sequence.append('4. Property Average Clause')
            current = adjusted
        else:
            notes.append(f"Average clause checked: property adequately insured ({insured_val} >= {actual_val}).")

    dep_pct = _opt_pct(details, 'depreciation_percent')
    if dep_pct is not None and dep_pct > ZERO:
        dep_amt = _q(current * dep_pct / HUNDRED)
        current = _q(max(ZERO, current - dep_amt))
        adjustments.append({'type': f'Property Depreciation ({dep_pct:.0f}%)', 'amount': float(dep_amt), 'reason': 'Applicable property depreciation.'})
        _add_ledger_step(
            ledger, step_num, f'Property Depreciation ({dep_pct:.0f}%)', -dep_amt, 'depreciation',
            f'{current + dep_amt} * (1 - {dep_pct}/100) = {current}',
            'Property Depreciation Clause',
            f"Applied {dep_pct:.2f}% depreciation.",
            running_total=current
        )
        step_num += 1

    salvage = _opt_non_neg(details, 'salvage_value') or ZERO
    if salvage > ZERO:
        sal_cut = min(current, salvage)
        current = _q(max(ZERO, current - sal_cut))
        adjustments.append({'type': 'Salvage Deduction', 'amount': float(sal_cut), 'reason': 'Salvage recovery offset.'})
        _add_ledger_step(
            ledger, step_num, 'Salvage Value Deduction', -sal_cut, 'salvage',
            f'{current + sal_cut} - {sal_cut} = {current}',
            'Property Salvage Clause',
            f"Deducted salvage value of ₹{sal_cut:,.2f}.",
            running_total=current
        )
        step_num += 1

    return current, step_num
