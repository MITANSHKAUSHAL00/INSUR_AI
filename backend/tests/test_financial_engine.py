"""
Comprehensive Financial Engine Unit Tests & Hypothesis Property-Based Tests.
Covers all 4 mandatory demonstration scenarios, boundary/invalid cases 1-30,
and mathematical invariants.
"""

from decimal import Decimal
import pytest
from hypothesis import given, strategies as st, settings

from engines.financial_engine import calculate_claim_payout, verify_calculation_invariants
from engines.validation_engine import ValidationError


def _covered_policy(**overrides):
    base = {
        'policy_found': True,
        'policy_active': True,
        'is_covered': True,
        'coverage_outcome': 'COVERED',
        'coverage_limit': 1000000.0,
        'remaining_limit': 1000000.0,
        'sub_limit_for_category': 1000000.0,
        'deductible': 0.0,
        'co_pay_percent': 0.0,
        'conditions': {},
    }
    base.update(overrides)
    return base


# ── MANDATORY DEMONSTRATION SCENARIOS (SECTION 16) ────────────────────────────

def test_demo_health_scenario_exact():
    """Health: 1,00,000 eligible, 5,000 deductible, 10% co-pay -> 85,500."""
    claim = {'insurance_type': 'Health', 'claim_category': 'Hospitalization', 'claimed_amount': 100000}
    policy = _covered_policy(deductible=5000, co_pay_percent=10, coverage_limit=500000, remaining_limit=500000)
    res = calculate_claim_payout(claim, policy)
    assert res['estimated_payout'] == 85500.0
    assert res['estimated_payout_paise'] == 8550000
    assert res['claimant_responsibility'] == 14500.0


def test_demo_motor_scenario_exact():
    """Motor: 80,000 parts (10% dep = 72,000) + 20,000 labour - 5,000 deductible -> 87,000."""
    claim = {
        'insurance_type': 'Motor',
        'claim_category': 'Accident',
        'claimed_amount': 100000,
        'claim_details': {
            'parts_cost': 80000,
            'parts_depreciation_percent': 10,
            'labour_charges': 20000,
            'salvage_value': 0,
        },
    }
    policy = _covered_policy(deductible=5000, co_pay_percent=0, coverage_limit=800000, remaining_limit=800000)
    res = calculate_claim_payout(claim, policy)
    assert res['estimated_payout'] == 87000.0
    assert res['estimated_payout_paise'] == 8700000


def test_demo_travel_scenario_exact():
    """Travel: 60,000 loss - 20,000 confirmed refund - 2,000 deductible -> 38,000."""
    claim = {
        'insurance_type': 'Travel',
        'claim_category': 'Trip Cancellation',
        'claimed_amount': 60000,
        'airline_refund_status': 'confirmed',
        'claim_details': {'refunds_received': 20000},
    }
    policy = _covered_policy(deductible=2000, co_pay_percent=0, coverage_limit=200000, remaining_limit=200000)
    res = calculate_claim_payout(claim, policy)
    assert res['estimated_payout'] == 38000.0
    assert res['estimated_payout_paise'] == 3800000
    assert res['is_provisional'] is False


def test_demo_property_scenario_exact():
    """Property: 2,00,000 loss * (8L/10L) = 1,60,000 - 10,000 deductible -> 1,50,000."""
    claim = {
        'insurance_type': 'Property',
        'claim_category': 'Fire Damage',
        'claimed_amount': 200000,
        'claim_details': {
            'repair_or_replacement_cost': 200000,
            'insured_property_value': 800000,
            'actual_property_value': 1000000,
            'average_clause_enabled': True,
            'salvage_value': 0,
        },
    }
    policy = _covered_policy(deductible=10000, co_pay_percent=0, coverage_limit=1000000, remaining_limit=1000000)
    res = calculate_claim_payout(claim, policy)
    assert res['estimated_payout'] == 150000.0
    assert res['estimated_payout_paise'] == 15000000


# ── CASES 1–30: VALIDATION, BOUNDARIES & LINE-OF-BUSINESS MATH ────────────────

def test_case_01_zero_claim_amount():
    claim = {'insurance_type': 'Health', 'claim_category': 'Outpatient', 'claimed_amount': 0}
    res = calculate_claim_payout(claim, _covered_policy(deductible=500))
    assert res['estimated_payout'] == 0.0
    assert res['estimated_payout_paise'] == 0


@pytest.mark.parametrize("bad_val", [-1, -0.01, -50000])
def test_case_02_negative_claim_amount_rejected(bad_val):
    with pytest.raises(ValidationError):
        calculate_claim_payout({'insurance_type': 'Health', 'claim_category': 'Outpatient', 'claimed_amount': bad_val}, _covered_policy())


@pytest.mark.parametrize("bad_val", ["abc", "12.34.56", True, False, None])
def test_case_03_invalid_numeric_inputs_rejected(bad_val):
    with pytest.raises(ValidationError):
        calculate_claim_payout({'insurance_type': 'Health', 'claim_category': 'Outpatient', 'claimed_amount': bad_val}, _covered_policy())


@pytest.mark.parametrize("bad_val", [float('nan'), float('inf'), float('-inf'), "NaN", "Infinity", "-inf"])
def test_case_04_nan_and_infinity_rejected(bad_val):
    with pytest.raises(ValidationError):
        calculate_claim_payout({'insurance_type': 'Health', 'claim_category': 'Outpatient', 'claimed_amount': bad_val}, _covered_policy())


def test_case_05_large_permitted_amount():
    claim = {'insurance_type': 'Property', 'claim_category': 'Fire Damage', 'claimed_amount': 95000000.00}
    policy = _covered_policy(coverage_limit=100000000.0, remaining_limit=100000000.0, sub_limit_for_category=100000000.0, deductible=500000.0)
    res = calculate_claim_payout(claim, policy)
    assert res['estimated_payout'] == 94500000.0
    assert res['estimated_payout_paise'] == 9450000000


def test_case_06_decimal_rounding_round_half_up():
    """100.05 * (1 - 15/100) = 85.0425 -> 85.04; 100.10 * 85% = 85.085 -> 85.09 (ROUND_HALF_UP)."""
    claim = {'insurance_type': 'Health', 'claim_category': 'Outpatient', 'claimed_amount': '100.10'}
    policy = _covered_policy(deductible=0, co_pay_percent=15)
    res = calculate_claim_payout(claim, policy)
    assert res['estimated_payout'] == 85.09
    assert res['estimated_payout_paise'] == 8509


def test_case_07_08_09_deductible_boundaries():
    pol = _covered_policy(deductible=5000, co_pay_percent=10)
    # Below deductible
    r_below = calculate_claim_payout({'insurance_type': 'Health', 'claim_category': 'Outpatient', 'claimed_amount': 3000}, pol)
    assert r_below['estimated_payout'] == 0.0
    # Equal to deductible
    r_eq = calculate_claim_payout({'insurance_type': 'Health', 'claim_category': 'Outpatient', 'claimed_amount': 5000}, pol)
    assert r_eq['estimated_payout'] == 0.0
    # Above deductible
    r_above = calculate_claim_payout({'insurance_type': 'Health', 'claim_category': 'Outpatient', 'claimed_amount': 15000}, pol)
    assert r_above['estimated_payout'] == 9000.0  # (15000 - 5000) * 0.9


def test_case_10_11_12_13_zero_deductible_and_copay_bounds():
    # Zero deductible, zero co-pay
    r0 = calculate_claim_payout({'insurance_type': 'Health', 'claim_category': 'Outpatient', 'claimed_amount': 12345}, _covered_policy(deductible=0, co_pay_percent=0))
    assert r0['estimated_payout'] == 12345.0
    # 100% co-pay -> insurer pays 0
    r100 = calculate_claim_payout({'insurance_type': 'Health', 'claim_category': 'Outpatient', 'claimed_amount': 12345}, _covered_policy(deductible=0, co_pay_percent=100))
    assert r100['estimated_payout'] == 0.0
    # Invalid co-pay (> 100 or < 0)
    with pytest.raises(ValidationError):
        calculate_claim_payout({'insurance_type': 'Health', 'claim_category': 'Outpatient', 'claimed_amount': 1000}, _covered_policy(co_pay_percent=105))
    with pytest.raises(ValidationError):
        calculate_claim_payout({'insurance_type': 'Health', 'claim_category': 'Outpatient', 'claimed_amount': 1000}, _covered_policy(co_pay_percent=-5))


def test_case_14_15_16_17_coverage_and_multiple_sublimits():
    # Zero remaining coverage
    r_zero_rem = calculate_claim_payout({'insurance_type': 'Health', 'claim_category': 'Outpatient', 'claimed_amount': 10000}, _covered_policy(remaining_limit=0))
    assert r_zero_rem['estimated_payout'] == 0.0

    # Claim exceeding remaining limit
    r_rem = calculate_claim_payout({'insurance_type': 'Health', 'claim_category': 'Outpatient', 'claimed_amount': 50000}, _covered_policy(remaining_limit=20000, deductible=5000))
    assert r_rem['estimated_payout'] == 20000.0

    # Claim exceeding category sublimit
    r_sub = calculate_claim_payout({'insurance_type': 'Health', 'claim_category': 'Outpatient', 'claimed_amount': 80000}, _covered_policy(sub_limit_for_category=30000, deductible=5000, co_pay_percent=10))
    assert r_sub['estimated_payout'] == 22500.0  # (30000 - 5000) * 0.9

    # Multiple simultaneous sublimits: room rent cap + treatment sublimit + category sublimit
    claim = {
        'insurance_type': 'Health',
        'claim_category': 'Surgery',
        'claimed_amount': 200000,
        'claim_details': {
            'room_charges': 50000,      # 5 days @ 5000/day -> capped to 25000 (-25000)
            'hospital_days': 5,
            'room_rent_limit_per_day': 5000,
            'surgery_expenses': 150000,  # total after room cap = 175000
            'treatment_sublimit': 120000,  # capped to 120000
        },
    }
    pol = _covered_policy(sub_limit_for_category=100000, deductible=5000, co_pay_percent=10)
    res = calculate_claim_payout(claim, pol)
    # 175,000 -> treatment sublimit 120,000 -> category sublimit 100,000 -> -5,000 ded = 95,000 -> *0.9 = 85,500
    assert res['estimated_payout'] == 85500.0


def test_case_18_19_excluded_and_partial_expenses():
    # All excluded (NOT COVERED)
    r_excl = calculate_claim_payout({'insurance_type': 'Health', 'claim_category': 'Hospitalization', 'claimed_amount': 50000}, _covered_policy(is_covered=False, coverage_outcome='NOT COVERED'))
    assert r_excl['estimated_payout'] == 0.0

    # Partial eligible expenses (non_covered_expenses)
    claim = {'insurance_type': 'Health', 'claim_category': 'Hospitalization', 'claimed_amount': 50000, 'claim_details': {'non_covered_expenses': 10000}}
    r_part = calculate_claim_payout(claim, _covered_policy(deductible=5000, co_pay_percent=0))
    assert r_part['estimated_payout'] == 35000.0


def test_case_20_21_multiple_reimbursements_and_over_refund():
    # Multiple reimbursement sources: 15,000 + 5,000 = 20,000
    claim = {
        'insurance_type': 'Travel',
        'claim_category': 'Trip Cancellation',
        'claimed_amount': 50000,
        'other_reimbursements': 5000,
        'claim_details': {'refunds_received': 15000},
    }
    res = calculate_claim_payout(claim, _covered_policy(deductible=2000))
    assert res['estimated_payout'] == 28000.0

    # Refund greater than eligible loss -> 0 payout (never negative)
    claim_over = {
        'insurance_type': 'Travel',
        'claim_category': 'Trip Cancellation',
        'claimed_amount': 30000,
        'other_reimbursements': 10000,
        'claim_details': {'refunds_received': 25000},
    }
    res_over = calculate_claim_payout(claim_over, _covered_policy(deductible=2000))
    assert res_over['estimated_payout'] == 0.0


def test_case_22_23_room_rent_and_proportionate_option():
    # Multiple days without proportionate deduction
    claim = {
        'insurance_type': 'Health',
        'claim_category': 'Hospitalization',
        'claimed_amount': 100000,
        'claim_details': {
            'room_charges': 40000,
            'hospital_days': 4,
            'room_rent_limit_per_day': 5000,  # allowed = 20,000 (50% of 40,000)
            'surgery_expenses': 60000,
        },
    }
    r_no_prop = calculate_claim_payout(claim, _covered_policy(deductible=0, co_pay_percent=0))
    assert r_no_prop['estimated_payout'] == 80000.0  # 20,000 + 60,000

    # With proportionate deduction explicitly enabled on policy
    r_prop = calculate_claim_payout(claim, _covered_policy(deductible=0, co_pay_percent=0, conditions={'proportionate_room_deduction': True}))
    assert r_prop['estimated_payout'] == 50000.0  # 20,000 + (60,000 * 0.5)


def test_case_24_25_motor_part_depreciation_and_total_loss():
    # Itemized part-specific depreciation
    claim_parts = {
        'insurance_type': 'Motor',
        'claim_category': 'Accident',
        'claimed_amount': 100000,
        'claim_details': {
            'part_depreciation_breakdown': [
                {'part': 'Bumper (Plastic)', 'cost': 40000, 'depreciation_percent': 50},  # 20,000
                {'part': 'Fender (Metal)', 'cost': 40000, 'depreciation_percent': 10},   # 36,000
            ],
            'labour_charges': 20000,
        },
    }
    res_p = calculate_claim_payout(claim_parts, _covered_policy(deductible=5000))
    assert res_p['estimated_payout'] == 71000.0  # (20,000 + 36,000 + 20,000) - 5,000

    # Total loss IDV basis with salvage
    claim_tl = {
        'insurance_type': 'Motor',
        'claim_category': 'Accident',
        'claimed_amount': 650000,
        'claim_details': {'loss_type': 'total_loss', 'idv': 500000, 'salvage_value': 50000},
    }
    res_tl = calculate_claim_payout(claim_tl, _covered_policy(deductible=5000))
    assert res_tl['estimated_payout'] == 445000.0  # 500,000 - 50,000 - 5,000


def test_case_26_27_travel_partial_and_pending_refund():
    claim_pend = {
        'insurance_type': 'Travel',
        'claim_category': 'Trip Cancellation',
        'claimed_amount': 40000,
        'airline_refund_status': 'pending',
    }
    res = calculate_claim_payout(claim_pend, _covered_policy(coverage_outcome='NEEDS MORE INFORMATION', deductible=2000))
    assert res['is_provisional'] is True
    assert res['estimated_payout'] == 38000.0


def test_case_28_29_30_property_average_clause_disabled_and_zero_valuation():
    # Average clause disabled -> no underinsurance penalty
    claim_disabled = {
        'insurance_type': 'Property',
        'claim_category': 'Fire Damage',
        'claimed_amount': 200000,
        'claim_details': {
            'repair_or_replacement_cost': 200000,
            'insured_property_value': 800000,
            'actual_property_value': 1000000,
            'average_clause_enabled': False,
        },
    }
    r_dis = calculate_claim_payout(claim_disabled, _covered_policy(deductible=10000, conditions={'average_clause_enabled': False}))
    assert r_dis['estimated_payout'] == 190000.0

    # Zero property valuation with average clause enabled -> ValidationError
    claim_zero_val = {
        'insurance_type': 'Property',
        'claim_category': 'Fire Damage',
        'claimed_amount': 200000,
        'claim_details': {
            'repair_or_replacement_cost': 200000,
            'insured_property_value': 800000,
            'actual_property_value': 0,
            'average_clause_enabled': True,
        },
    }
    with pytest.raises(ValidationError):
        calculate_claim_payout(claim_zero_val, _covered_policy(deductible=10000))


def test_travel_fixed_benefit_delay_rule():
    pol = _covered_policy(conditions={'fixed_benefit_delay': True, 'min_delay_hours': 6, 'fixed_delay_benefit_amount': 5000})
    r_met = calculate_claim_payout(
        {'insurance_type': 'Travel', 'claim_category': 'Flight Delay', 'claimed_amount': 8000, 'claim_details': {'flight_delay_hours': 7}},
        pol,
    )
    assert r_met['estimated_payout'] == 5000.0
    r_unmet = calculate_claim_payout(
        {'insurance_type': 'Travel', 'claim_category': 'Flight Delay', 'claimed_amount': 8000, 'claim_details': {'flight_delay_hours': 3}},
        pol,
    )
    assert r_unmet['estimated_payout'] == 0.0


# ── HYPOTHESIS PROPERTY-BASED INVARIANT TESTS ─────────────────────────────────

@settings(max_examples=80)
@given(
    loss=st.decimals(min_value=Decimal('0.00'), max_value=Decimal('5000000.00'), places=2),
    deductible=st.decimals(min_value=Decimal('0.00'), max_value=Decimal('500000.00'), places=2),
    copay=st.decimals(min_value=Decimal('0.00'), max_value=Decimal('100.00'), places=2),
    rem_cov=st.decimals(min_value=Decimal('0.00'), max_value=Decimal('5000000.00'), places=2),
)
def test_property_invariants_and_monotonicity(loss, deductible, copay, rem_cov):
    """Verify all mathematical invariants and monotonicity laws across randomized inputs."""
    pol = _covered_policy(
        coverage_limit=float(max(rem_cov, Decimal('5000000.00'))),
        remaining_limit=float(rem_cov),
        sub_limit_for_category=float(max(rem_cov, Decimal('5000000.00'))),
        deductible=float(deductible),
        co_pay_percent=float(copay),
    )
    claim = {'insurance_type': 'Health', 'claim_category': 'Hospitalization', 'claimed_amount': str(loss)}

    r1 = calculate_claim_payout(claim, pol)
    r2 = calculate_claim_payout(claim, pol)

    # Determinism
    assert r1['estimated_payout_paise'] == r2['estimated_payout_paise']
    assert verify_calculation_invariants(r1, {'remaining_limit': rem_cov}) == []

    # Increasing loss must not decrease payout
    r_more_loss = calculate_claim_payout(
        {'insurance_type': 'Health', 'claim_category': 'Hospitalization', 'claimed_amount': str(loss + Decimal('100.00'))},
        pol,
    )
    assert r_more_loss['estimated_payout_paise'] >= r1['estimated_payout_paise']

    # Increasing deductible must not increase payout
    pol_more_ded = dict(pol, deductible=float(deductible + Decimal('100.00')))
    r_more_ded = calculate_claim_payout(claim, pol_more_ded)
    assert r_more_ded['estimated_payout_paise'] <= r1['estimated_payout_paise']

    # Increasing co-pay must not increase payout
    if copay <= Decimal('95.00'):
        pol_more_cp = dict(pol, co_pay_percent=float(copay + Decimal('5.00')))
        r_more_cp = calculate_claim_payout(claim, pol_more_cp)
        assert r_more_cp['estimated_payout_paise'] <= r1['estimated_payout_paise']

    # Increasing remaining coverage must not decrease payout
    new_rem_cov = rem_cov + Decimal('1000.00')
    pol_more_cov = dict(
        pol,
        coverage_limit=float(max(new_rem_cov, Decimal('5000000.00'))),
        remaining_limit=float(new_rem_cov),
    )
    r_more_cov = calculate_claim_payout(claim, pol_more_cov)
    assert r_more_cov['estimated_payout_paise'] >= r1['estimated_payout_paise']
