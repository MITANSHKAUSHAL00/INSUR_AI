"""
Agent 7: Claim Assessment Agent.

Synthesizes outputs from all 6 preceding agents:
1. Classification
2. Document Verification
3. Policy Verification
4. Domain Analysis
5. Billing (Deterministic Financial Engine)
6. Fraud & Anomaly Detection

Hard safeguards:
- Failed essential agents block approval recommendations.
- Confirmed NOT COVERED claims cannot be recommended for approval.
- Unresolved policy conditions or missing info request info or manual review.
- Never fabricates arbitrary confidence percentages for deterministic rule decisions;
  reports rule check outcomes and ML scores separately.
"""

import logging
from gemini_service import summarize_claim_assessment

logger = logging.getLogger(__name__)


class AssessmentAgent:
    """Synthesizes all preceding agent outputs into an auditable recommendation."""

    def analyze(
        self,
        claim_data: dict,
        classification_result: dict,
        document_result: dict,
        policy_result: dict,
        domain_result: dict,
        billing_result: dict,
        anomaly_result: dict,
        execution_errors: list | None = None,
    ) -> dict:
        claim_number = claim_data.get('claim_number', '?')
        logger.info(f"[AssessmentAgent] Synthesizing 7-agent decision for {claim_number}")

        classification_result = classification_result or {}
        document_result = document_result or {}
        policy_result = policy_result or {}
        domain_result = domain_result or {}
        billing_result = billing_result or {}
        anomaly_result = anomaly_result or {}
        execution_errors = execution_errors or []

        reasons = []
        rule_checks = {}

        # 1. Essential agent execution check
        essential_failed = bool(execution_errors) or any(
            (r or {}).get('status') == 'failed'
            for r in (classification_result, document_result, policy_result, domain_result, billing_result, anomaly_result)
        )
        rule_checks['essential_agents_succeeded'] = not essential_failed

        # 2. Policy eligibility check
        policy_found = bool(policy_result.get('policy_found', False))
        coverage_outcome = policy_result.get('coverage_outcome', 'NEEDS MORE INFORMATION')
        is_covered = bool(policy_result.get('is_covered', False))
        rule_checks['policy_verified'] = policy_found and coverage_outcome in ('COVERED', 'PARTIALLY COVERED')

        if not policy_found:
            reasons.append(f"❌ Policy Verification: {policy_result.get('explanation', 'Policy not found in registry.')}")
        elif coverage_outcome == 'NOT COVERED':
            reasons.append(f"❌ Policy Coverage Denied ({policy_result.get('rule_clause_used')}): {policy_result.get('explanation')}")
        elif coverage_outcome == 'PARTIALLY COVERED':
            reasons.append(f"⚠️ Partial Coverage ({policy_result.get('rule_clause_used')}): {policy_result.get('explanation')}")
        elif coverage_outcome == 'NEEDS MORE INFORMATION':
            reasons.append(f"ℹ️ Policy Conditions Pending: {policy_result.get('explanation')}")
        else:
            reasons.append(f"✅ Policy Eligible ({policy_result.get('rule_clause_used')}): {policy_result.get('explanation')}")

        # 3. Classification agreement check
        type_match = bool(classification_result.get('type_agreement', True))
        cat_match = bool(classification_result.get('category_confirmed', True))
        needs_ml_confirm = bool(classification_result.get('requires_human_confirmation', False))
        rule_checks['classification_agreed'] = type_match and cat_match and not needs_ml_confirm
        if not type_match or needs_ml_confirm:
            reasons.append(f"⚠️ Classification Review: {classification_result.get('reasoning', 'Classification mismatch or low ML score.')}")
        elif not cat_match:
            reasons.append(f"ℹ️ Category Note: Submitted '{claim_data.get('claim_category')}' vs ML prediction '{classification_result.get('predicted_category')}'.")
        else:
            reasons.append(f"✅ Classification Aligned: {classification_result.get('predicted_insurance_type')} / {classification_result.get('predicted_category')}.")

        # 4. Document verification check
        doc_status = document_result.get('overall_status', 'missing')
        missing_docs = document_result.get('missing_documents') or []
        all_files_valid = bool(document_result.get('all_files_valid', True))
        rule_checks['documents_sufficient'] = (doc_status in ('complete', 'pending_verification')) and all_files_valid and not missing_docs
        if not all_files_valid:
            reasons.append("❌ Document Integrity: One or more uploaded files are empty or corrupted.")
        elif doc_status == 'missing' or missing_docs:
            reasons.append(f"⚠️ Missing Documents: {', '.join(missing_docs[:3]) or 'Required documents not uploaded.'}")
        elif doc_status == 'pending_verification':
            reasons.append("ℹ️ Documents Uploaded: Supporting images/unparsed files require officer visual check.")
        else:
            reasons.append("✅ Documents Verified: Core supporting documents validated and recognized.")

        # 5. Domain analysis check
        dom_out = domain_result.get('output') or {}
        dom_flags = dom_out.get('domain_flags') or []
        rule_checks['domain_checks_clear'] = len(dom_flags) == 0
        if dom_flags:
            reasons.append(f"⚠️ Domain Rules ({len(dom_flags)} flag(s)): {'; '.join(dom_flags[:2])}")
        else:
            reasons.append("✅ Domain Rules: Underwriting plausibility checks passed.")

        # 6. Financial billing summary
        claimed_amount = float(billing_result.get('claimed_amount') or claim_data.get('claimed_amount') or 0.0)
        calculated_payout = float(billing_result.get('estimated_payout') or 0.0)
        is_provisional = bool(billing_result.get('is_provisional', False))
        reasons.append(
            f"💰 Financial Engine: Claimed ₹{claimed_amount:,.2f} -> Calculated Payout ₹{calculated_payout:,.2f}"
            + (" (Provisional)" if is_provisional else "") + "."
        )

        # 7. Anomaly detection check
        anomaly_risk = str(anomaly_result.get('risk_level') or 'low').lower()
        anomaly_flags = anomaly_result.get('flags') or []
        rule_checks['anomaly_risk_acceptable'] = anomaly_risk != 'high'
        if anomaly_risk == 'high':
            reasons.append(f"❌ High Anomaly Risk ({anomaly_result.get('risk_score', 0)}/100): {'; '.join(anomaly_flags[:2])}")
        elif anomaly_risk == 'medium':
            reasons.append(f"⚠️ Moderate Anomaly Indicators ({anomaly_result.get('risk_score', 0)}/100): {'; '.join(anomaly_flags[:2])}")
        else:
            reasons.append("✅ Anomaly Check: No high-risk inconsistencies detected.")

        # ── Decision Matrix (Strict Safety Precedence) ───────────────────────
        if essential_failed:
            decision = 'review'
            decision_label = 'Manual investigation required'
            recommended_action = f"Essential agent failure ({'; '.join(execution_errors)}). Manual review required; automatic approval blocked."
        elif coverage_outcome == 'NOT COVERED' or (policy_found and not is_covered):
            decision = 'reject'
            decision_label = 'Not covered under configured policy'
            recommended_action = f"Recommend rejection: {policy_result.get('explanation', 'Not covered under policy terms.')}"
        elif not policy_found or doc_status in ('missing', 'invalid') or not all_files_valid or coverage_outcome == 'NEEDS MORE INFORMATION' or is_provisional:
            decision = 'request_more_info'
            decision_label = 'Additional documents required'
            missing_list = list(policy_result.get('missing_information') or []) + list(missing_docs)
            recommended_action = (
                f"Request missing information/documents before settlement: {'; '.join(missing_list[:3]) or 'Confirm policy & supporting documents'}."
            )
        elif anomaly_risk == 'high' or not type_match or needs_ml_confirm or len(dom_flags) > 0 or doc_status == 'pending_verification' or anomaly_risk == 'medium':
            decision = 'review'
            decision_label = 'Manual investigation required'
            recommended_action = "Route to claims officer for manual verification of flagged domain/anomaly/classification or visual document items."
        elif coverage_outcome == 'PARTIALLY COVERED':
            decision = 'partial_approve'
            decision_label = 'Partial reimbursement recommended'
            recommended_action = f"Recommend partial approval for ₹{calculated_payout:,.2f} (subject to officer confirmation and policy sub-limits)."
        else:
            decision = 'approve'
            decision_label = 'Ready for officer approval'
            recommended_action = f"All policy, document, domain, and anomaly checks passed. Recommend officer approval for ₹{calculated_payout:,.2f}."

        passed_rules = sum(1 for v in rule_checks.values() if v)
        rule_pass_ratio = round(passed_rules / len(rule_checks), 4)

        narrative = summarize_claim_assessment(claim_data, {
            'classification': classification_result,
            'document': document_result,
            'policy': policy_result,
            'domain': domain_result,
            'billing': billing_result,
            'anomaly': anomaly_result,
            'decision': decision,
            'recommended_action': recommended_action,
        })

        return {
            'status': 'success',
            'decision': decision,
            'decision_label': decision_label,
            'recommended_action': recommended_action,
            'rule_checks': rule_checks,
            'rules_passed': passed_rules,
            'rules_total': len(rule_checks),
            'rule_pass_ratio': rule_pass_ratio,
            'confidence_score': rule_pass_ratio,
            'confidence_label': f"{passed_rules}/{len(rule_checks)} Deterministic Checks Passed",
            'ml_type_score': classification_result.get('type_model_score'),
            'ml_category_score': classification_result.get('category_model_score'),
            'reasons': reasons,
            'summary': narrative['summary'],
            'ai_used': narrative['ai_used'],
            'ai_mode': 'gemini-narrative' if narrative['ai_used'] else 'deterministic-local-summary',
        }
