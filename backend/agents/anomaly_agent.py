"""
Agent 6: Explainable Fraud and Anomaly Detection Agent.

Checks:
- Impossible / future dates and delayed filings
- Duplicate invoice / claim references
- Duplicate document SHA-256 hashes (within claim or across claims)
- Inconsistent expense totals
- Conflicting policy or incident information
- Unusual claim frequency & duplicate claims
- Suspicious reimbursement inconsistencies
- Configurable high-value review thresholds

Does NOT flag a deductible exceeding a claim as fraud (that legitimately produces ₹0 payout).
Does NOT treat missing documents as proof of fraud.
Uses policy-calculated payout from BillingAgent, never user-entered payout.
"""

import logging
from datetime import datetime, date
import database as db

logger = logging.getLogger(__name__)

DEFAULT_HIGH_VALUE_THRESHOLDS = {
    'Health': 500000.0,
    'Motor': 600000.0,
    'Travel': 150000.0,
    'Property': 2500000.0,
}


class AnomalyAgent:
    """Explainable deterministic anomaly and risk-indicator engine."""

    def __init__(self, high_value_thresholds: dict | None = None):
        self.high_value_thresholds = high_value_thresholds or DEFAULT_HIGH_VALUE_THRESHOLDS

    def analyze(
        self,
        claim_data: dict,
        policy_result: dict = None,
        billing_result: dict = None,
        all_claims: list = None,
        document_result: dict = None,
    ) -> dict:
        claim_number = claim_data.get('claim_number', '?')
        logger.info(f"[AnomalyAgent] Running explainable anomaly checks for claim {claim_number}")

        policy_result = policy_result or {}
        billing_result = billing_result or {}
        document_result = document_result or {}
        details = dict(claim_data.get('claim_details') or {})

        flags = []
        risk_indicators = []
        risk_score = 0

        insurance_type = str(claim_data.get('insurance_type') or '').strip()
        incident_date_str = str(claim_data.get('incident_date') or '').strip()
        description = str(claim_data.get('description') or '').strip()
        claimed_amount = float(claim_data.get('claimed_amount') or 0.0)
        calculated_payout = float(billing_result.get('estimated_payout') or 0.0)

        # ── 1. Impossible / Future Dates & Late Filing ────────────────────────
        if incident_date_str:
            try:
                inc_date = datetime.strptime(incident_date_str, '%Y-%m-%d').date()
                today = date.today()
                if inc_date > today:
                    msg = f"Incident date '{incident_date_str}' is in the future (logically impossible)."
                    flags.append(msg)
                    risk_indicators.append({'check': 'Impossible Date', 'severity': 'HIGH', 'detail': msg})
                    risk_score += 40
                elif (today - inc_date).days > 730:
                    msg = f"Incident occurred over 2 years ago ({incident_date_str}); late filing review required."
                    flags.append(msg)
                    risk_indicators.append({'check': 'Delayed Filing', 'severity': 'MEDIUM', 'detail': msg})
                    risk_score += 15
            except (ValueError, TypeError):
                msg = f"Malformed incident date '{incident_date_str}'."
                flags.append(msg)
                risk_indicators.append({'check': 'Date Format', 'severity': 'MEDIUM', 'detail': msg})
                risk_score += 15

        # ── 2. Policy & Identity Conflicts ────────────────────────────────────
        if not policy_result.get('policy_found'):
            msg = f"Policy '{claim_data.get('policy_number') or 'None'}' not found in policy registry."
            flags.append(msg)
            risk_indicators.append({'check': 'Unverified Policy', 'severity': 'HIGH', 'detail': msg})
            risk_score += 35
        elif policy_result.get('policy_type') and policy_result['policy_type'].lower() != insurance_type.lower():
            msg = f"Policy type conflict: Claim filed under {insurance_type}, policy is {policy_result['policy_type']}."
            flags.append(msg)
            risk_indicators.append({'check': 'Policy Type Conflict', 'severity': 'HIGH', 'detail': msg})
            risk_score += 35

        if policy_result.get('policy_found') and policy_result.get('policyholder_match') is False:
            msg = f"Policyholder mismatch: Claim filed by '{claim_data.get('customer_name')}' vs policy holder '{policy_result.get('policy_holder')}'."
            flags.append(msg)
            risk_indicators.append({'check': 'Policyholder Mismatch', 'severity': 'MEDIUM', 'detail': msg})
            risk_score += 20

        # ── 3. Financial & Expense Consistency (using calculated payout) ───────
        if calculated_payout > claimed_amount and claimed_amount > 0:
            msg = f"Calculated payout (₹{calculated_payout:,.2f}) exceeds claimed amount (₹{claimed_amount:,.2f})."
            flags.append(msg)
            risk_indicators.append({'check': 'Payout Exceeds Claim', 'severity': 'HIGH', 'detail': msg})
            risk_score += 35

        # Check itemized sum vs claimed amount inconsistency
        item_keys = (
            'room_charges', 'surgery_expenses', 'doctor_charges', 'pharmacy_expenses',
            'diagnostic_charges', 'icu_expenses', 'parts_cost', 'labour_charges',
            'flight_expenses', 'hotel_expenses', 'other_eligible_expenses',
        )
        itemized_vals = [float(details[k]) for k in item_keys if k in details and details[k] not in (None, '')]
        if itemized_vals and claimed_amount > 0:
            item_sum = sum(itemized_vals)
            if abs(item_sum - claimed_amount) > max(100.0, claimed_amount * 0.25):
                msg = f"Itemized expense breakdown (₹{item_sum:,.2f}) diverges significantly from claimed total (₹{claimed_amount:,.2f})."
                flags.append(msg)
                risk_indicators.append({'check': 'Expense Total Mismatch', 'severity': 'MEDIUM', 'detail': msg})
                risk_score += 20

        # Suspicious reimbursement inconsistency (refund > claimed loss)
        other_reimb = float(claim_data.get('other_reimbursements') or details.get('other_reimbursements') or 0.0)
        refunds_rec = float(details.get('refunds_received') or 0.0)
        if (other_reimb + refunds_rec) > claimed_amount and claimed_amount > 0:
            msg = f"Reported refunds/reimbursements (₹{other_reimb + refunds_rec:,.2f}) exceed total claimed loss (₹{claimed_amount:,.2f})."
            flags.append(msg)
            risk_indicators.append({'check': 'Reimbursement Overclaim', 'severity': 'HIGH', 'detail': msg})
            risk_score += 25

        # Configurable high-value review threshold
        hv_thresh = float(self.high_value_thresholds.get(insurance_type, 1000000.0))
        if claimed_amount > hv_thresh:
            msg = f"High-value {insurance_type} claim (₹{claimed_amount:,.2f}) exceeds configurable review threshold (₹{hv_thresh:,.2f})."
            flags.append(msg)
            risk_indicators.append({'check': 'High Value Threshold', 'severity': 'MEDIUM', 'detail': msg})
            risk_score += 15

        # ── 4. Duplicate Document SHA-256 Hashes (within claim & across DB) ───
        dup_within = document_result.get('duplicate_hashes') or []
        if dup_within:
            msg = f"Duplicate document content detected within submission ({len(dup_within)} duplicate hash pair(s))."
            flags.append(msg)
            risk_indicators.append({'check': 'Duplicate Document Hash', 'severity': 'HIGH', 'detail': msg})
            risk_score += 25

        cross_dup_msg = self._check_cross_claim_document_hashes(claim_data.get('id'), document_result.get('documents_validated') or [])
        if cross_dup_msg:
            flags.append(cross_dup_msg)
            risk_indicators.append({'check': 'Cross-Claim Document Reuse', 'severity': 'HIGH', 'detail': cross_dup_msg})
            risk_score += 30

        # ── 5. Duplicate Invoice Reference Check ──────────────────────────────
        invoice_ref = str(details.get('invoice_number') or '').strip()
        if invoice_ref and all_claims:
            for other in all_claims:
                if other.get('id') == claim_data.get('id'):
                    continue
                other_det = other.get('claim_details') or {}
                if isinstance(other_det, dict) and str(other_det.get('invoice_number') or '').strip().lower() == invoice_ref.lower():
                    msg = f"Duplicate invoice reference '{invoice_ref}' already used in claim {other.get('claim_number')}."
                    flags.append(msg)
                    risk_indicators.append({'check': 'Duplicate Invoice Reference', 'severity': 'HIGH', 'detail': msg})
                    risk_score += 35
                    break

        # ── 6. Duplicate Claim & Claim Frequency Detection ────────────────────
        if all_claims:
            dup_res = self._check_duplicate_and_frequency(claim_data, all_claims)
            flags.extend(dup_res['flags'])
            risk_indicators.extend(dup_res['indicators'])
            risk_score += dup_res['score']

        # ── 7. Brief Description Indicator ────────────────────────────────────
        if len(description) < 15:
            msg = "Claim description is very brief (< 15 characters); manual clarification recommended."
            flags.append(msg)
            risk_indicators.append({'check': 'Brief Description', 'severity': 'LOW', 'detail': msg})
            risk_score += 10

        risk_score = min(risk_score, 100)
        if risk_score >= 60:
            risk_level = 'high'
        elif risk_score >= 30:
            risk_level = 'medium'
        else:
            risk_level = 'low'

        return {
            'status': 'success',
            'risk_level': risk_level,
            'risk_score': risk_score,
            'flags': flags,
            'risk_indicators': risk_indicators,
            'total_flags': len(flags),
            'disclaimer': (
                "Risk indicators highlight statistical or factual inconsistencies for human review. "
                "They are NOT proof of fraud, and missing documents or deductibles exceeding a claim are not treated as fraud."
            ),
        }

    def _check_cross_claim_document_hashes(self, current_claim_id, validated_docs: list) -> str:
        hashes = [d.get('file_hash') for d in validated_docs if d.get('file_hash')]
        if not hashes:
            return ''
        try:
            conn = db.get_connection()
            try:
                cur = conn.cursor()
                for fh in hashes:
                    cur.execute(
                        """
                        SELECT c.claim_number FROM documents d
                        JOIN claims c ON c.id = d.claim_id
                        WHERE d.file_hash = ? AND d.claim_id != ?
                        LIMIT 1
                        """,
                        (fh, current_claim_id or -1),
                    )
                    row = cur.fetchone()
                    if row:
                        return f"Uploaded document matches SHA-256 hash already submitted on claim {row['claim_number']}."
            finally:
                conn.close()
        except Exception:
            pass
        return ''

    def _check_duplicate_and_frequency(self, claim_data: dict, all_claims: list) -> dict:
        flags = []
        indicators = []
        score = 0

        customer = str(claim_data.get('customer_name') or '').lower().strip()
        insurance_type = str(claim_data.get('insurance_type') or '').strip()
        incident_date = str(claim_data.get('incident_date') or '').strip()
        current_id = claim_data.get('id')
        current_num = claim_data.get('claim_number', '')
        recent_count = 0

        for other in all_claims:
            if other.get('id') == current_id or other.get('claim_number') == current_num:
                continue
            other_cust = str(other.get('customer_name') or '').lower().strip()
            other_type = str(other.get('insurance_type') or '').strip()
            other_date = str(other.get('incident_date') or '').strip()

            if other_cust and other_cust == customer and other_type == insurance_type and other_date == incident_date:
                msg = f"Potential duplicate claim: {other.get('claim_number')} shares claimant, type, and incident date."
                flags.append(msg)
                indicators.append({'check': 'Duplicate Claim', 'severity': 'HIGH', 'detail': msg})
                score += 40
                break

            try:
                d1 = datetime.strptime(incident_date, '%Y-%m-%d').date()
                d2 = datetime.strptime(other_date, '%Y-%m-%d').date()
                if other_cust and other_cust == customer and other_type == insurance_type and abs((d1 - d2).days) <= 30:
                    recent_count += 1
            except (ValueError, TypeError):
                pass

        if recent_count >= 2:
            msg = f"Elevated claim velocity: {recent_count + 1} {insurance_type} claims for claimant within 30 days."
            flags.append(msg)
            indicators.append({'check': 'Claim Frequency', 'severity': 'MEDIUM', 'detail': msg})
            score += 20
        elif recent_count == 1:
            msg = f"Repeat {insurance_type} claim filed by same claimant within 30 days."
            flags.append(msg)
            indicators.append({'check': 'Repeat Claim', 'severity': 'LOW', 'detail': msg})
            score += 10

        return {'flags': flags, 'indicators': indicators, 'score': score}
