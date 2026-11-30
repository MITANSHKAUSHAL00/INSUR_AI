"""
Configurable Domain Underwriting Rules Engine for Health, Motor, Travel, and Property.

All thresholds and criteria are configurable demonstration policy rules—never presented
as universal statutory insurance regulations or medical diagnoses.
"""

from .taxonomy import normalize_category

DEFAULT_DOMAIN_CONFIG = {
    'Health': {
        'outpatient_high_threshold': 50000.0,
        'preauth_required_threshold': 100000.0,
        'max_expected_stay_days': 30,
    },
    'Motor': {
        'minor_damage_cost_threshold': 80000.0,
        'total_loss_ratio_threshold': 0.75,
        'windscreen_typical_limit': 35000.0,
    },
    'Travel': {
        'high_delay_claim_threshold': 30000.0,
        'min_delay_hours_standard': 4.0,
    },
    'Property': {
        'surveyor_required_threshold': 250000.0,
        'salvage_assessment_threshold': 100000.0,
    },
}


def evaluate_domain_rules(
    claim_data: dict,
    classification_result: dict,
    policy_result: dict,
    document_result: dict,
    config: dict | None = None,
) -> dict:
    """
    Perform structured domain-specific checks using claim inputs, structured details,
    and policy configuration.
    """
    cfg = config or DEFAULT_DOMAIN_CONFIG
    insurance_type = str(claim_data.get('insurance_type') or '').strip()
    raw_cat = classification_result.get('classified_category') or claim_data.get('claim_category') or ''
    category = normalize_category(insurance_type, raw_cat) or raw_cat
    description = str(claim_data.get('description') or '').lower()
    amount = float(claim_data.get('claimed_amount') or 0.0)
    details = dict(claim_data.get('claim_details') or {})
    policy_conds = dict((policy_result or {}).get('conditions') or {})

    findings = []
    domain_flags = []
    checks_passed = 0
    checks_total = 0
    metrics = {'rule_basis': 'Configurable Demonstration Policy Rules (non-statutory)'}

    if insurance_type == 'Health':
        h_cfg = cfg['Health']
        checks_total = 4
        hospital_days = details.get('hospital_days')
        room_charges = details.get('room_charges')
        icu_expenses = details.get('icu_expenses')

        # 1. Setting vs category consistency
        if category in ('Hospitalization', 'Surgery'):
            inpatient_signals = ['surgery', 'operation', 'admission', 'hospital', 'icu', 'ward', 'inpatient', 'appendectomy', 'stay']
            if (hospital_days and int(hospital_days) > 0) or (room_charges and float(room_charges) > 0) or any(k in description for k in inpatient_signals):
                checks_passed += 1
                findings.append(f"Clinical setting aligns with {category} claim (demo rule).")
            else:
                domain_flags.append(f"Claim categorized as {category} lacks inpatient stay days or admission details.")
                findings.append(f"Review note: {category} claim lacks explicit inpatient admission details.")
        elif category == 'Outpatient':
            threshold = float(policy_conds.get('outpatient_high_threshold', h_cfg['outpatient_high_threshold']))
            if amount > threshold:
                domain_flags.append(f"Outpatient amount ₹{amount:,.2f} exceeds demo threshold ₹{threshold:,.2f}.")
                findings.append(f"Review note: Outpatient claim exceeds demonstration threshold of ₹{threshold:,.2f}.")
            else:
                checks_passed += 1
                findings.append("Outpatient expenditure is within demonstration routine care threshold.")
        else:
            checks_passed += 1
            findings.append(f"Health category '{category}' aligns with structured claim profile.")

        # 2. Length of stay check (using structured hospital_days when provided)
        if hospital_days is not None and str(hospital_days).strip() != '':
            days_val = int(hospital_days)
            metrics['hospital_days'] = days_val
            if days_val > h_cfg['max_expected_stay_days']:
                domain_flags.append(f"Hospital stay of {days_val} days exceeds demo review threshold ({h_cfg['max_expected_stay_days']} days).")
                findings.append(f"Extended stay ({days_val} days) flagged for clinical bill audit.")
            else:
                checks_passed += 1
                findings.append(f"Structured inpatient duration recorded: {days_val} day(s).")
        else:
            checks_passed += 1
            metrics['hospital_days'] = 'Not itemized'
            findings.append("No separate inpatient day count entered; evaluated on claim summary.")

        # 3. Pre-authorization threshold check
        preauth_limit = float(policy_conds.get('requires_preauth_above', h_cfg['preauth_required_threshold']))
        metrics['preauth_threshold'] = preauth_limit
        if amount > preauth_limit and category in ('Hospitalization', 'Surgery'):
            domain_flags.append(f"Claimed amount ₹{amount:,.2f} exceeds demo pre-authorization threshold ₹{preauth_limit:,.2f}.")
            findings.append(f"Demo policy rule: Verify hospital pre-authorization for claims above ₹{preauth_limit:,.2f}.")
        else:
            checks_passed += 1
            findings.append("Claim is within standard pre-authorization rule threshold.")

        # 4. Emergency vs elective & ICU indicator (informational, not medical diagnosis)
        is_emergency = any(k in description for k in ['emergency', 'acute', 'trauma', 'accident', 'sudden', 'urgent'])
        icu_used = bool(icu_expenses and float(icu_expenses) > 0) or ('icu' in description or 'intensive care' in description)
        metrics['admission_type_indicator'] = 'Emergency' if is_emergency else 'Planned / Unspecified'
        metrics['icu_indicated'] = icu_used
        checks_passed += 1
        findings.append(f"Admission indicator: {metrics['admission_type_indicator']}; ICU indicated: {'Yes' if icu_used else 'No'}.")

    elif insurance_type == 'Motor':
        m_cfg = cfg['Motor']
        checks_total = 3
        idv = float(details.get('idv') or 0)
        parts = float(details.get('parts_cost') or 0)
        labour = float(details.get('labour_charges') or 0)
        loss_type = str(details.get('loss_type') or '').lower()

        # 1. Total loss / IDV ratio & repair consistency
        if idv > 0 and amount > idv * m_cfg['total_loss_ratio_threshold'] and loss_type != 'total_loss':
            domain_flags.append(f"Repair estimate (₹{amount:,.2f}) exceeds {int(m_cfg['total_loss_ratio_threshold']*100)}% of IDV (₹{idv:,.2f}); evaluate constructive total loss.")
            findings.append("Demo underwriting rule: Estimate exceeds 75% IDV total-loss review threshold.")
        elif category == 'Windscreen Damage' and amount > m_cfg['windscreen_typical_limit']:
            domain_flags.append(f"Windscreen claim ₹{amount:,.2f} exceeds demo typical threshold ₹{m_cfg['windscreen_typical_limit']:,.2f}.")
            findings.append("Review note: Windscreen replacement amount requires workshop invoice verification.")
        else:
            checks_passed += 1
            findings.append("Repair estimate is consistent with motor category & IDV parameters.")

        metrics['idv'] = idv or 'Not specified'
        metrics['parts_labour_split'] = f"Parts ₹{parts:,.0f} / Labour ₹{labour:,.0f}" if (parts or labour) else 'Flat estimate'

        # 2. Third-party liability check
        if category == 'Third-party Liability' or any(k in description for k in ['third party', 'third-party', 'pedestrian', 'other vehicle']):
            metrics['third_party_involvement'] = True
            domain_flags.append("Third-party liability involvement requires manual legal/surveyor assessment and police FIR.")
            findings.append("Third-party liability detected: Mandatory manual review required under demo rules.")
        else:
            metrics['third_party_involvement'] = False
            checks_passed += 1
            findings.append("No third-party liability exposure identified.")

        # 3. Vehicle & loss-type completeness
        if details.get('vehicle_registration') or parts > 0 or labour > 0 or idv > 0:
            checks_passed += 1
            findings.append("Structured motor valuation/repair parameters provided.")
        else:
            checks_passed += 1
            findings.append("Evaluated on claim summary (provide IDV and parts/labour split for detailed depreciation).")

    elif insurance_type == 'Travel':
        t_cfg = cfg['Travel']
        checks_total = 3
        delay_hrs = float(details.get('flight_delay_hours') or 0)
        refund_status = str(claim_data.get('airline_refund_status') or details.get('airline_refund_status') or 'none').lower()

        # 1. Category & carrier refund consistency
        if category == 'Trip Cancellation' and refund_status in ('pending', 'unconfirmed', 'unknown'):
            domain_flags.append("Carrier refund status is pending; final unreimbursed loss cannot be confirmed yet.")
            findings.append("Warning: Airline/carrier refund statement pending confirmation.")
        else:
            checks_passed += 1
            findings.append(f"Travel category '{category}' and reimbursement status verified.")

        # 2. Delay threshold check
        if category == 'Flight Delay':
            metrics['flight_delay_hours'] = delay_hrs
            if delay_hrs > 0 and delay_hrs < t_cfg['min_delay_hours_standard']:
                domain_flags.append(f"Reported delay ({delay_hrs}h) is below standard demo minimum ({t_cfg['min_delay_hours_standard']}h).")
                findings.append("Review note: Delay duration below demonstration threshold.")
            elif amount > t_cfg['high_delay_claim_threshold']:
                domain_flags.append(f"Flight delay expense ₹{amount:,.2f} exceeds demo threshold ₹{t_cfg['high_delay_claim_threshold']:,.2f}.")
                findings.append("Review note: Delay claim requires itemized meal/lodging receipts.")
            else:
                checks_passed += 1
                findings.append("Flight delay claim aligns with demonstration thresholds.")
        else:
            checks_passed += 1
            findings.append("Travel occurrence parameters checked against category rules.")

        # 3. Subrogation / carrier liability note
        metrics['carrier_refund_status'] = refund_status
        checks_passed += 1
        findings.append(f"Carrier refund / offset status: {refund_status}.")

    elif insurance_type == 'Property':
        p_cfg = cfg['Property']
        checks_total = 3
        insured_val = float(details.get('insured_property_value') or policy_conds.get('insured_property_value') or 0)
        actual_val = float(details.get('actual_property_value') or policy_conds.get('actual_property_value') or 0)
        avg_enabled = bool(details.get('average_clause_enabled') or policy_conds.get('average_clause_enabled', False))

        # 1. Peril & valuation check
        if avg_enabled and insured_val > 0 and actual_val > 0 and insured_val < actual_val:
            ratio = insured_val / actual_val
            metrics['underinsurance_ratio'] = round(ratio, 4)
            domain_flags.append(
                f"Property underinsured ({ratio*100:.1f}%): Insured ₹{insured_val:,.0f} vs Actual ₹{actual_val:,.0f}. Average clause applies."
            )
            findings.append(f"Underinsurance detected ({ratio*100:.1f}%); Average Clause reduces payable loss proportionally.")
        else:
            checks_passed += 1
            findings.append("Property peril and valuation parameters checked.")

        # 2. Surveyor inspection threshold
        surveyor_limit = float(policy_conds.get('surveyor_required_above', p_cfg['surveyor_required_threshold']))
        if amount > surveyor_limit:
            domain_flags.append(f"Property loss ₹{amount:,.2f} exceeds ₹{surveyor_limit:,.2f}; licensed surveyor inspection required.")
            findings.append(f"Demo rule: Physical surveyor inspection required above ₹{surveyor_limit:,.2f}.")
        else:
            checks_passed += 1
            findings.append("Property claim is within desk-assessment threshold.")

        # 3. Incident report & salvage applicability
        salvage_applicable = amount > p_cfg['salvage_assessment_threshold']
        metrics['salvage_assessment_applicable'] = salvage_applicable
        checks_passed += 1
        findings.append(f"Salvage recovery check: {'Applicable' if salvage_applicable else 'Not triggered'}.")

    else:
        checks_total = 1
        checks_passed = 1
        findings.append("General demonstration domain checks evaluated.")

    status = 'warning' if domain_flags else 'passed'
    return {
        'agent_name': 'Domain Analysis',
        'purpose': 'Applies configurable line-of-business underwriting rules across Health, Motor, Travel, and Property claims.',
        'status': status,
        'processing_method': 'Configurable Domain Underwriting Rules Engine',
        'findings': findings,
        'output': {
            'line_of_business': insurance_type,
            'claim_category': category,
            'domain_checks_passed': checks_passed,
            'domain_checks_total': checks_total,
            'domain_flags': domain_flags,
            'domain_flags_count': len(domain_flags),
            'domain_metrics': metrics,
        },
    }
