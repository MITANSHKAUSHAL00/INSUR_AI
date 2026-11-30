"""
Agent 3: Policy Verification Agent.

Retrieves structured policy records exclusively from SQLite (never substitutes
hardcoded fallback policies or POL-GENERAL). Evaluates:
- Policy existence & policyholder identity
- Insurance type & covered event (using canonical taxonomy)
- Effective date, expiry date, cancellation date ON THE INCIDENT DATE
- Waiting periods (exact day boundary) & emergency exceptions
- Negation-aware exclusion detection (distinguishes confirmed exclusions from ambiguous mentions)
- Remaining aggregate coverage & category sub-limits
- Required conditions and evidence
"""

import logging
import re
from datetime import datetime, date
import database as db
from engines.taxonomy import normalize_category

logger = logging.getLogger(__name__)

NEGATION_PATTERNS = [
    r'\bno\b', r'\bnot\b', r'\bnever\b', r'\bwithout\b', r'\bnone\b',
    r'\bruled\s+out\b', r'\bnegative\s+for\b', r'\bdenied\b', r'\babsent\b',
    r'\bnon[\-\s]', r'\bneither\b', r'\bnor\b', r'\bexcludes?\s+no\b',
]
NEGATION_RE = re.compile('|'.join(NEGATION_PATTERNS), re.IGNORECASE)


def _evaluate_exclusion_in_text(exclusion: str, text: str) -> str:
    """
    Determine whether an exclusion term in narrative text is:
    - 'none': not mentioned
    - 'negated': explicitly negated in the local clause (e.g. 'no cosmetic surgery was performed')
    - 'ambiguous': hedged/uncertain (e.g. 'suspected', 'possible', 'investigating')
    - 'confirmed': affirmed in narrative
    """
    exc_clean = exclusion.strip().lower()
    if not exc_clean or not text:
        return 'none'

    # Split into clauses/sentences so negation in one sentence does not affect another
    clauses = re.split(r'[.;!\n]+', text.lower())
    saw_negated = False
    saw_ambiguous = False

    for clause in clauses:
        idx = clause.find(exc_clean)
        if idx == -1:
            continue
        # Look at window of up to 45 chars (roughly 5-7 words) immediately preceding match
        prefix = clause[max(0, idx - 45):idx]
        if NEGATION_RE.search(prefix):
            saw_negated = True
            continue
        if any(h in prefix for h in ('suspected', 'possible', 'unconfirmed', 'alleged', 'pending investigation', 'rule out')):
            saw_ambiguous = True
            continue
        return 'confirmed'

    if saw_ambiguous:
        return 'ambiguous'
    if saw_negated:
        return 'negated'
    return 'none'


class PolicyAgent:
    """Verifies policy terms, coverage dates on incident date, waiting periods, exclusions, and balances."""

    def analyze(self, claim_data: dict, documents: list = None) -> dict:
        policy_number = str(claim_data.get('policy_number') or '').strip()
        insurance_type = str(claim_data.get('insurance_type') or '').strip()
        raw_category = str(claim_data.get('claim_category') or '').strip()
        claim_category = normalize_category(insurance_type, raw_category) or raw_category
        incident_date_str = str(claim_data.get('incident_date') or '').strip()
        claimed_amount = float(claim_data.get('claimed_amount') or 0.0)
        description = str(claim_data.get('description') or '')
        customer_name = str(claim_data.get('customer_name') or '').strip()
        if documents is None:
            documents = claim_data.get('documents') or []

        logger.info(f"[PolicyAgent] Verifying SQLite policy '{policy_number}' for {insurance_type}/{claim_category}")

        evidence_considered = [
            f"Submitted Policy Number: {policy_number or 'Missing'}",
            f"Claim Insurance Type: {insurance_type}",
            f"Claim Category (Canonical): {claim_category}",
            f"Incident Date: {incident_date_str}",
            f"Claimed Amount: ₹{claimed_amount:,.2f}",
            f"Uploaded Documents: {len(documents)}",
        ]

        # ── 1. Missing policy number ─────────────────────────────────────────
        if not policy_number or policy_number.upper() in ('POL-GENERAL', 'POL-HEALTH-GENERAL', 'POL-MOTOR-GENERAL', 'POL-TRAVEL-GENERAL', 'POL-PROPERTY-GENERAL'):
            return self._not_found_result(
                policy_number or 'None',
                evidence_considered,
                ['Valid policy number is required; generic placeholders are not valid insurance contracts.'],
                'No specific policy contract number provided. Cannot confirm coverage without a valid policy record.',
            )

        # ── 2. Lookup exclusively from SQLite ────────────────────────────────
        policy = db.get_policy(policy_number)
        if not policy:
            return self._not_found_result(
                policy_number,
                evidence_considered,
                [f"Policy '{policy_number}' not found in SQLite policy registry."],
                f"Policy number '{policy_number}' does not exist in policy records. Unconfirmed coverage cannot be approved.",
            )

        policy_holder = str(policy.get('policy_holder') or '')
        policy_type = str(policy.get('insurance_type') or '')
        policy_status = str(policy.get('status') or 'active').lower()
        eff_date_str = str(policy.get('effective_date') or '')
        exp_date_str = str(policy.get('expiry_date') or '')
        cancel_date_str = policy.get('cancellation_date')
        cov_limit = float(policy.get('coverage_limit') or 0.0)
        rem_limit = float(policy.get('remaining_limit') or 0.0)
        deductible = float(policy.get('deductible') or 0.0)
        co_pay_pct = float(policy.get('co_pay_percent') or 0.0)
        waiting_period = int(policy.get('waiting_period_days') or 0)
        covered_events = list(policy.get('covered_events') or [])
        exclusions = list(policy.get('exclusions') or [])
        sub_limits = dict(policy.get('sub_limits') or {})
        conditions = dict(policy.get('conditions') or {})
        policy_version = int(policy.get('version') or 1)

        # Lookup sub-limit using canonical or raw category
        sub_limit = cov_limit
        for k_cand in (claim_category, raw_category):
            if k_cand in sub_limits:
                sub_limit = float(sub_limits[k_cand])
                break

        # Policyholder identity check
        is_generic_holder = ('generic' in policy_holder.lower()) or ('[demo' in policy_holder.lower())
        holder_match = True if is_generic_holder or not customer_name else (policy_holder.lower() == customer_name.lower())

        evidence_considered.extend([
            f"Policy Holder: {policy_holder} (Identity match: {'Yes' if holder_match else 'Mismatch - Review'})",
            f"Policy Type: {policy_type} | Version: v{policy_version}",
            f"Policy Term: {eff_date_str} to {exp_date_str} (Status: {policy_status})",
            f"Coverage Limit: ₹{cov_limit:,.2f} | Remaining Balance: ₹{rem_limit:,.2f}",
            f"Deductible: ₹{deductible:,.2f} | Co-pay: {co_pay_pct:.0f}% | Waiting Period: {waiting_period}d",
            f"Category Sub-limit ({claim_category}): ₹{sub_limit:,.2f}",
        ])

        base_meta = {
            'status': 'success',
            'policy_found': True,
            'policy_number': policy_number,
            'policy_version': policy_version,
            'policy_holder': policy_holder,
            'policyholder_match': holder_match,
            'policy_type': policy_type,
            'effective_date': eff_date_str,
            'expiry_date': exp_date_str,
            'coverage_limit': cov_limit,
            'remaining_limit': rem_limit,
            'sub_limit_for_category': sub_limit,
            'sub_limits': sub_limits,
            'deductible': deductible,
            'co_pay_percent': co_pay_pct,
            'waiting_period_days': waiting_period,
            'covered_events': covered_events,
            'exclusions': exclusions,
            'conditions': conditions,
            'evidence_considered': evidence_considered,
        }

        # ── 3. Insurance Type Mismatch ───────────────────────────────────────
        if policy_type.lower() != insurance_type.lower():
            msg = f"Category mismatch: Claim is '{insurance_type}', but policy '{policy_number}' covers '{policy_type}'."
            return {
                **base_meta,
                'policy_active': policy_status == 'active',
                'coverage_outcome': 'NOT COVERED',
                'rule_clause_used': f"Clause 1.2: Line of Business Scope ({policy_type} vs {insurance_type})",
                'missing_information': [],
                'explanation': msg,
                'is_covered': False,
                'exclusion_triggered': False,
                'triggered_exclusions': [],
                'issues': [msg],
                'warnings': [],
            }

        # ── 4. Parse Dates & Check Future / Effective / Expiry / Cancellation ─
        try:
            inc_date = datetime.strptime(incident_date_str, '%Y-%m-%d').date()
            start_date = datetime.strptime(eff_date_str, '%Y-%m-%d').date()
            end_date = datetime.strptime(exp_date_str, '%Y-%m-%d').date()
            cancel_date = datetime.strptime(cancel_date_str, '%Y-%m-%d').date() if cancel_date_str else None
        except (ValueError, TypeError):
            msg = f"Invalid incident or policy date format ('{incident_date_str}')."
            return {
                **base_meta,
                'policy_active': policy_status == 'active',
                'coverage_outcome': 'NEEDS MORE INFORMATION',
                'rule_clause_used': 'Clause 2.1: Incident Date Verification',
                'missing_information': [msg],
                'explanation': msg,
                'is_covered': False,
                'exclusion_triggered': False,
                'triggered_exclusions': [],
                'issues': [msg],
                'warnings': [],
            }

        if inc_date > date.today():
            msg = f"Incident date ({incident_date_str}) is in the future relative to today ({date.today().isoformat()})."
            return {
                **base_meta,
                'policy_active': policy_status == 'active',
                'coverage_outcome': 'NOT COVERED',
                'rule_clause_used': 'Clause 2.0: Future Incident Date Prohibition',
                'missing_information': [],
                'explanation': msg,
                'is_covered': False,
                'exclusion_triggered': False,
                'triggered_exclusions': [],
                'issues': [msg],
                'warnings': [],
            }

        if inc_date < start_date:
            msg = f"Incident date ({incident_date_str}) precedes policy commencement date ({eff_date_str})."
            return {
                **base_meta,
                'policy_active': policy_status == 'active',
                'coverage_outcome': 'NOT COVERED',
                'rule_clause_used': f"Clause 2.1: Policy Commencement ({eff_date_str})",
                'missing_information': [],
                'explanation': msg,
                'is_covered': False,
                'exclusion_triggered': False,
                'triggered_exclusions': [],
                'issues': [msg],
                'warnings': [],
            }

        if inc_date > end_date:
            msg = f"Incident date ({incident_date_str}) is after policy expiry date ({exp_date_str}). Policy was expired at time of loss."
            return {
                **base_meta,
                'policy_active': False,
                'coverage_outcome': 'NOT COVERED',
                'rule_clause_used': f"Clause 2.2: Policy Expiry Provision (Expired: {exp_date_str})",
                'missing_information': [],
                'explanation': msg,
                'is_covered': False,
                'exclusion_triggered': False,
                'triggered_exclusions': [],
                'issues': [msg],
                'warnings': [],
            }

        if cancel_date and inc_date >= cancel_date:
            msg = f"Policy was cancelled on {cancel_date_str}, prior to or on incident date ({incident_date_str})."
            return {
                **base_meta,
                'policy_active': False,
                'coverage_outcome': 'NOT COVERED',
                'rule_clause_used': f"Clause 2.3: Policy Cancellation Date ({cancel_date_str})",
                'missing_information': [],
                'explanation': msg,
                'is_covered': False,
                'exclusion_triggered': False,
                'triggered_exclusions': [],
                'issues': [msg],
                'warnings': [],
            }

        if policy_status in ('cancelled', 'lapsed', 'suspended') and not cancel_date:
            msg = f"Policy '{policy_number}' has status '{policy_status}' and provides no active coverage."
            return {
                **base_meta,
                'policy_active': False,
                'coverage_outcome': 'NOT COVERED',
                'rule_clause_used': f"Clause 2.0: Policy Status ({policy_status})",
                'missing_information': [],
                'explanation': msg,
                'is_covered': False,
                'exclusion_triggered': False,
                'triggered_exclusions': [],
                'issues': [msg],
                'warnings': [],
            }

        # Historical incident inside [effective_date, expiry_date] is active on incident date
        policy_active_on_incident = True

        # ── 5. Waiting Period Check (Exact boundary + Emergency Exception) ───
        if waiting_period > 0:
            days_elapsed = (inc_date - start_date).days
            if days_elapsed < waiting_period:
                emergency_exc_enabled = bool(conditions.get('emergency_waiting_period_exception', False))
                is_emergency_claim = any(w in description.lower() for w in ('emergency', 'accident', 'acute trauma', 'casualty'))
                if emergency_exc_enabled and is_emergency_claim:
                    evidence_considered.append(
                        f"Waiting-period emergency exception applied (day {days_elapsed} < {waiting_period}d; emergency indicator present)."
                    )
                else:
                    msg = f"Incident occurred {days_elapsed} day(s) after inception, inside the {waiting_period}-day waiting period."
                    return {
                        **base_meta,
                        'policy_active': policy_active_on_incident,
                        'coverage_outcome': 'NOT COVERED',
                        'rule_clause_used': f"Clause 3.2: Waiting Period ({waiting_period} Days; Elapsed: {days_elapsed}d)",
                        'missing_information': [],
                        'explanation': msg,
                        'is_covered': False,
                        'exclusion_triggered': False,
                        'triggered_exclusions': [],
                        'issues': [msg],
                        'warnings': [],
                    }

        # ── 6. Remaining Coverage Exhaustion Check ───────────────────────────
        if rem_limit <= 0:
            msg = "Remaining policy coverage balance is ₹0.00 (exhausted)."
            return {
                **base_meta,
                'policy_active': policy_active_on_incident,
                'coverage_outcome': 'NOT COVERED',
                'rule_clause_used': 'Clause 5.1: Aggregate Coverage Limit Exhausted',
                'missing_information': [],
                'explanation': msg,
                'is_covered': False,
                'exclusion_triggered': False,
                'triggered_exclusions': [],
                'issues': [msg],
                'warnings': [],
            }

        # ── 7. Negation-Aware Exclusion Checks ───────────────────────────────
        confirmed_exclusions = []
        ambiguous_exclusions = []
        negated_exclusions = []

        for exc in exclusions:
            status_in_desc = _evaluate_exclusion_in_text(exc, description)
            status_in_cat = 'confirmed' if exc.strip().lower() == claim_category.lower() else 'none'
            if status_in_desc == 'confirmed' or status_in_cat == 'confirmed':
                confirmed_exclusions.append(exc)
            elif status_in_desc == 'ambiguous':
                ambiguous_exclusions.append(exc)
            elif status_in_desc == 'negated':
                negated_exclusions.append(exc)

        if negated_exclusions:
            evidence_considered.append(
                f"Negated exclusion mentions cleared (not triggered): {', '.join(negated_exclusions)}"
            )

        if confirmed_exclusions:
            exc_str = ", ".join(f"'{x}'" for x in confirmed_exclusions)
            msg = f"Loss triggers confirmed policy exclusion(s): {exc_str}."
            return {
                **base_meta,
                'policy_active': policy_active_on_incident,
                'coverage_outcome': 'NOT COVERED',
                'rule_clause_used': f"Clause 4.1: General Exclusions ({exc_str})",
                'missing_information': [],
                'explanation': msg,
                'is_covered': False,
                'exclusion_triggered': True,
                'triggered_exclusions': confirmed_exclusions,
                'ambiguous_exclusions': ambiguous_exclusions,
                'negated_exclusions': negated_exclusions,
                'issues': [msg],
                'warnings': [],
            }

        # ── 8. Covered Events Validation ─────────────────────────────────────
        missing_information = []
        warnings = []
        event_match = True
        if covered_events:
            norm_events = {normalize_category(insurance_type, ce).lower() for ce in covered_events} | {ce.lower() for ce in covered_events}
            cat_match = (claim_category.lower() in norm_events) or (raw_category.lower() in norm_events)
            if not cat_match:
                event_match = False
                missing_information.append(
                    f"Claim category '{claim_category}' is not listed among covered events ({', '.join(covered_events)})."
                )

        if ambiguous_exclusions:
            missing_information.append(
                f"Ambiguous exclusion indicator(s) require officer clarification: {', '.join(ambiguous_exclusions)}."
            )

        if not holder_match:
            warnings.append(
                f"Claimant '{customer_name}' differs from named policyholder '{policy_holder}'."
            )

        # ── 9. Evidence / Documentation / Pending Refund Conditions ──────────
        if not documents or len(documents) == 0:
            missing_information.append("Supporting documentation is required to substantiate the loss.")

        airline_refund_status = str(claim_data.get('airline_refund_status') or '').strip().lower()
        if insurance_type == 'Travel' and claim_category == 'Trip Cancellation':
            if airline_refund_status in ('pending', 'unconfirmed', 'unknown'):
                missing_information.append("Airline / carrier refund confirmation or settlement statement is pending.")

        # ── 10. Determine Structured Coverage Outcome ────────────────────────
        if not event_match:
            coverage_outcome = 'NOT COVERED' if not ambiguous_exclusions else 'NEEDS MORE INFORMATION'
            rule_clause_used = 'Clause 3.1: Covered Perils Schedule'
            explanation = f"Event '{claim_category}' is outside covered events for policy '{policy_number}'."
            is_covered = False
        elif missing_information:
            coverage_outcome = 'NEEDS MORE INFORMATION'
            rule_clause_used = 'Clause 6.1: Loss Substantiation & Verification Conditions'
            explanation = f"Coverage verification requires additional information: {'; '.join(missing_information)}"
            is_covered = True
        elif claimed_amount > sub_limit or claimed_amount > rem_limit:
            coverage_outcome = 'PARTIALLY COVERED'
            effective_cap = min(sub_limit, rem_limit)
            rule_clause_used = f"Clause 5.3: Sub-limit / Aggregate Cap (₹{effective_cap:,.2f})"
            explanation = f"Covered up to applicable limit of ₹{effective_cap:,.2f}; excess amount above limit is unreimbursed."
            is_covered = True
            warnings.append(f"Claimed ₹{claimed_amount:,.2f} exceeds applicable cap ₹{effective_cap:,.2f}.")
        else:
            coverage_outcome = 'COVERED'
            rule_clause_used = conditions.get('clause_code') or f"Clause 3.0: Policy In-Force Schedule ({claim_category})"
            explanation = f"Claim qualifies under policy '{policy_number}' (v{policy_version}) on incident date {incident_date_str}."
            is_covered = True

        return {
            **base_meta,
            'policy_active': policy_active_on_incident,
            'coverage_outcome': coverage_outcome,
            'rule_clause_used': rule_clause_used,
            'missing_information': missing_information,
            'explanation': explanation,
            'is_covered': is_covered,
            'exclusion_triggered': False,
            'triggered_exclusions': [],
            'ambiguous_exclusions': ambiguous_exclusions,
            'negated_exclusions': negated_exclusions,
            'issues': [],
            'warnings': warnings,
            'note': 'Verified against live SQLite policy schedule (no hardcoded fallback policies used).',
        }

    def _not_found_result(self, policy_number: str, evidence: list, missing: list, explanation: str) -> dict:
        return {
            'status': 'success',
            'policy_found': False,
            'policy_active': False,
            'policy_number': policy_number,
            'policy_version': None,
            'coverage_outcome': 'NEEDS MORE INFORMATION',
            'rule_clause_used': 'Clause 1.0: Policy Schedule Verification',
            'evidence_considered': evidence,
            'missing_information': missing,
            'explanation': explanation,
            'coverage_limit': 0.0,
            'remaining_limit': 0.0,
            'sub_limit_for_category': 0.0,
            'sub_limits': {},
            'deductible': 0.0,
            'co_pay_percent': 0.0,
            'exclusions': [],
            'conditions': {},
            'exclusion_triggered': False,
            'triggered_exclusions': [],
            'is_covered': False,
            'issues': missing,
            'warnings': [],
        }
