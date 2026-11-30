"""
Main Controller.
Orchestrates all 7 specialized agents sequentially without bypassing Policy or Domain agents:
1. Claim Classification (Local Trained Scikit-learn ML Model)
2. Document Verification (Format, SHA-256 hash, PDF text, optional OCR, checklists)
3. Policy Verification (Live SQLite policies, incident-date evaluation, negation-aware exclusions)
4. Domain Analysis (Configurable line-of-business underwriting rules)
5. Billing (Centralized Decimal/paise Financial Engine)
6. Fraud & Anomaly Detection (Explainable rules using calculated payout)
7. Claim Assessment (Multi-factor synthesis & safeguards)
"""

import logging
import time
from agents.classification_agent import ClassificationAgent
from agents.document_agent import DocumentAgent
from agents.policy_agent import PolicyAgent
from agents.domain_agent import DomainAgent
from agents.billing_agent import BillingAgent
from agents.anomaly_agent import AnomalyAgent
from agents.assessment_agent import AssessmentAgent
import database as db
from engines.validation_engine import ValidationError, to_paise

logger = logging.getLogger(__name__)


class ClaimController:
    """Multi-agent coordinator tracking all 7 registered agents genuinely."""

    def __init__(self):
        self.classification_agent = ClassificationAgent()
        self.document_agent = DocumentAgent()
        self.policy_agent = PolicyAgent()
        self.domain_agent = DomainAgent()
        self.billing_agent = BillingAgent()
        self.anomaly_agent = AnomalyAgent()
        self.assessment_agent = AssessmentAgent()

        self.registered_agents = {
            'classification': {
                'id': 'classification',
                'name': 'Claim Classification Agent',
                'agent': self.classification_agent,
                'purpose': 'Predicts insurance type and claim category using locally trained Scikit-learn TF-IDF models and flags mismatches.',
                'processing_method': 'Local Supervised ML (TF-IDF + Scikit-learn)',
                'inputs_description': 'Claim description, submitted insurance type, submitted category.',
                'outputs_description': 'Predicted type & category, model probability scores, mismatch/confirmation flags.',
            },
            'document': {
                'id': 'document',
                'name': 'Document Verification Agent',
                'agent': self.document_agent,
                'purpose': 'Validates binary file formats, SHA-256 hashes, PDF text content, optional OCR, and category checklists.',
                'processing_method': 'Deterministic File Signature, Hash & Content Validator',
                'inputs_description': 'Uploaded files, declared doc types, category checklist requirements.',
                'outputs_description': 'Per-file verification status, completeness %, missing items, duplicate hashes.',
            },
            'policy': {
                'id': 'policy',
                'name': 'Policy Verification Agent',
                'agent': self.policy_agent,
                'purpose': 'Verifies live SQLite policy records, coverage on incident date, waiting periods, negation-aware exclusions, and remaining balances.',
                'processing_method': 'Deterministic SQLite Policy Schedule Engine',
                'inputs_description': 'Policy number, incident date, category, live SQLite policy record.',
                'outputs_description': 'Coverage outcome (COVERED/PARTIALLY COVERED/NOT COVERED/NEEDS MORE INFO), clauses, balances.',
            },
            'domain': {
                'id': 'domain',
                'name': 'Domain Analysis Agent',
                'agent': self.domain_agent,
                'purpose': 'Applies configurable line-of-business underwriting rules for Health, Motor, Travel, and Property.',
                'processing_method': 'Configurable Domain Underwriting Rules Engine',
                'inputs_description': 'Insurance type, structured claim details, policy conditions.',
                'outputs_description': 'Domain rule flags, checks passed, underwriting metrics.',
            },
            'billing': {
                'id': 'billing',
                'name': 'Billing Agent',
                'agent': self.billing_agent,
                'purpose': 'Computes deterministic payable payout and itemized ledger using exact Decimal/paise arithmetic.',
                'processing_method': 'Deterministic Decimal/Paise Financial Engine',
                'inputs_description': 'Validated claimed expenses, structured line items, verified policy terms.',
                'outputs_description': 'Calculated estimated payout (INR & paise), itemized ledger, claimant share.',
            },
            'anomaly': {
                'id': 'anomaly',
                'name': 'Fraud & Anomaly Detection Agent',
                'agent': self.anomaly_agent,
                'purpose': 'Flags impossible dates, duplicate hashes/invoices, conflicting data, and high-value review thresholds.',
                'processing_method': 'Explainable Deterministic Consistency & Velocity Rules',
                'inputs_description': 'Claim fields, policy result, calculated payout, SHA-256 hashes, historical claims.',
                'outputs_description': 'Risk level (low/medium/high), risk score, itemized explainable indicators.',
            },
            'assessment': {
                'id': 'assessment',
                'name': 'Claim Assessment Agent',
                'agent': self.assessment_agent,
                'purpose': 'Synthesizes all 6 agent outputs into an auditable recommendation with safety guards.',
                'processing_method': 'Multi-Factor Deterministic Decision Matrix (+ Optional Narrative)',
                'inputs_description': 'Outputs and execution states of Agents 1–6.',
                'outputs_description': 'Recommendation (approve/partial_approve/reject/request_more_info/review), rule checklist, summary.',
            },
        }

    def get_registered_agents_count(self) -> int:
        return len(self.registered_agents)

    def get_registered_agents_info(self) -> list:
        return [
            {
                'id': k,
                'name': v['name'],
                'purpose': v['purpose'],
                'processing_method': v['processing_method'],
                'inputs_description': v['inputs_description'],
                'outputs_description': v['outputs_description'],
            }
            for k, v in self.registered_agents.items()
        ]

    def run_analysis(self, claim_id: int) -> dict:
        logger.info(f"[Controller] Starting full 7-agent analysis for claim ID {claim_id}")

        claim = db.get_claim_by_id(claim_id)
        if not claim:
            return {'success': False, 'error': f'Claim {claim_id} not found'}

        if claim['status'] in ('approved', 'rejected', 'settled') and not claim.get('reopened'):
            return {
                'success': False,
                'error': f"Claim is finalized with status '{claim['status']}'. Reopen the claim before re-analyzing.",
            }

        all_claims = db.get_all_claims()
        documents = claim.get('documents', [])
        results = {}
        execution_log = {}
        errors = []

        # ── 1. CLAIM CLASSIFICATION ──────────────────────────────────────────
        t0 = time.perf_counter()
        try:
            raw_cls = self.classification_agent.analyze(claim)
            ms = round((time.perf_counter() - t0) * 1000, 1)
            cls_status = 'failed' if raw_cls.get('status') == 'error' else ('warning' if raw_cls.get('requires_human_confirmation') or not raw_cls.get('type_agreement') else 'passed')
            findings = [
                f"Predicted {raw_cls.get('predicted_insurance_type')} ({raw_cls.get('type_model_score', 0):.1%}) / "
                f"{raw_cls.get('predicted_category')} ({raw_cls.get('category_model_score', 0):.1%}) via {raw_cls.get('classification_method')}.",
                f"Submitted: {raw_cls.get('submitted_insurance_type')} / {raw_cls.get('submitted_category')} ({raw_cls.get('agreement_status', 'N/A')}).",
            ]
            if raw_cls.get('mismatch_flags'):
                findings.extend(raw_cls['mismatch_flags'])

            results['classification'] = {
                **raw_cls,
                'agent_name': 'Claim Classification',
                'purpose': self.registered_agents['classification']['purpose'],
                'status': cls_status,
                'processing_method': f"{raw_cls.get('algorithm', 'Local ML')} ({raw_cls.get('classification_method')})",
                'findings': findings,
                'output': raw_cls,
                'execution_time_ms': ms,
            }
            execution_log['classification'] = {
                'ran': True,
                'status': 'executed' if cls_status != 'failed' else 'failed',
                'reason': findings[0],
            }
            if cls_status == 'failed':
                errors.append(f"Classification failed: {raw_cls.get('reasoning')}")
            db.save_agent_result(claim_id, 'classification', results['classification'])
        except Exception as e:
            logger.error(f"[Controller] Classification error: {e}", exc_info=True)
            errors.append(f"Classification error: {e}")
            results['classification'] = {
                'agent_name': 'Claim Classification',
                'status': 'failed',
                'findings': [f"Execution failed: {e}"],
                'output': {'error': str(e)},
            }
            execution_log['classification'] = {'ran': False, 'status': 'failed', 'reason': str(e)}
            db.save_agent_result(claim_id, 'classification', results['classification'])

        # ── 2. DOCUMENT VERIFICATION ─────────────────────────────────────────
        t0 = time.perf_counter()
        try:
            raw_doc = self.document_agent.analyze(claim, documents)
            ms = round((time.perf_counter() - t0) * 1000, 1)
            doc_status = raw_doc.get('overall_status', 'missing')
            comp_pct = raw_doc.get('completeness_percent', 0)
            ui_status = (
                'passed' if doc_status == 'complete' and raw_doc.get('all_files_valid')
                else 'flagged' if doc_status == 'invalid' or not raw_doc.get('all_files_valid')
                else 'warning'
            )
            doc_findings = [
                f"Document completeness: {comp_pct}% ({doc_status}).",
                raw_doc.get('status_message', ''),
            ]
            if raw_doc.get('missing_documents'):
                doc_findings.append(f"Missing core items: {', '.join(raw_doc['missing_documents'])}.")
            results['document'] = {
                **raw_doc,
                'agent_name': 'Document Verification',
                'purpose': self.registered_agents['document']['purpose'],
                'status': ui_status,
                'processing_method': self.registered_agents['document']['processing_method'],
                'findings': doc_findings,
                'output': raw_doc,
                'execution_time_ms': ms,
            }
            execution_log['document'] = {'ran': True, 'status': 'executed', 'reason': doc_findings[0]}
            db.save_agent_result(claim_id, 'document', results['document'])
        except Exception as e:
            logger.error(f"[Controller] Document error: {e}", exc_info=True)
            errors.append(f"Document error: {e}")
            results['document'] = {'agent_name': 'Document Verification', 'status': 'failed', 'findings': [str(e)], 'output': {'error': str(e)}}
            execution_log['document'] = {'ran': False, 'status': 'failed', 'reason': str(e)}
            db.save_agent_result(claim_id, 'document', results['document'])

        # ── 3. POLICY VERIFICATION (ACTIVE) ──────────────────────────────────
        t0 = time.perf_counter()
        try:
            valid_docs_for_policy = [
                d for d in (results.get('document', {}).get('documents_validated') or [])
                if d.get('is_valid', True)
            ]
            raw_pol = self.policy_agent.analyze(claim, documents=valid_docs_for_policy)
            ms = round((time.perf_counter() - t0) * 1000, 1)
            cov_outcome = raw_pol.get('coverage_outcome', 'NEEDS MORE INFORMATION')
            pol_ui_status = (
                'passed' if cov_outcome == 'COVERED'
                else 'flagged' if cov_outcome == 'NOT COVERED'
                else 'warning'
            )
            pol_findings = [
                f"Coverage Outcome: {cov_outcome} ({raw_pol.get('rule_clause_used')}).",
                raw_pol.get('explanation', ''),
            ]
            if raw_pol.get('warnings'):
                pol_findings.extend(raw_pol['warnings'])
            results['policy'] = {
                **raw_pol,
                'agent_name': 'Policy Verification',
                'purpose': self.registered_agents['policy']['purpose'],
                'status': pol_ui_status,
                'processing_method': self.registered_agents['policy']['processing_method'],
                'findings': pol_findings,
                'output': raw_pol,
                'execution_time_ms': ms,
            }
            execution_log['policy'] = {'ran': True, 'status': 'executed', 'reason': pol_findings[0]}
            db.save_agent_result(claim_id, 'policy', results['policy'])
        except Exception as e:
            logger.error(f"[Controller] Policy error: {e}", exc_info=True)
            errors.append(f"Policy error: {e}")
            results['policy'] = {
                'agent_name': 'Policy Verification',
                'status': 'failed',
                'policy_found': False,
                'is_covered': False,
                'coverage_outcome': 'NEEDS MORE INFORMATION',
                'findings': [str(e)],
                'output': {'error': str(e)},
            }
            execution_log['policy'] = {'ran': False, 'status': 'failed', 'reason': str(e)}
            db.save_agent_result(claim_id, 'policy', results['policy'])

        # ── 4. DOMAIN ANALYSIS (ACTIVE) ──────────────────────────────────────
        t0 = time.perf_counter()
        try:
            raw_dom = self.domain_agent.analyze(
                claim,
                results.get('classification', {}),
                results.get('policy', {}),
                results.get('document', {}),
            )
            ms = round((time.perf_counter() - t0) * 1000, 1)
            raw_dom['execution_time_ms'] = ms
            results['domain'] = raw_dom
            execution_log['domain'] = {
                'ran': True,
                'status': 'executed',
                'reason': f"Evaluated {raw_dom['output']['domain_checks_total']} configurable domain rule checks.",
            }
            db.save_agent_result(claim_id, 'domain', results['domain'])
        except Exception as e:
            logger.error(f"[Controller] Domain error: {e}", exc_info=True)
            errors.append(f"Domain error: {e}")
            results['domain'] = {'agent_name': 'Domain Analysis', 'status': 'failed', 'findings': [str(e)], 'output': {'error': str(e)}}
            execution_log['domain'] = {'ran': False, 'status': 'failed', 'reason': str(e)}
            db.save_agent_result(claim_id, 'domain', results['domain'])

        # ── 5. BILLING (DETERMINISTIC FINANCIAL ENGINE) ──────────────────────
        t0 = time.perf_counter()
        try:
            raw_bill = self.billing_agent.analyze(claim, results.get('policy', {}))
            ms = round((time.perf_counter() - t0) * 1000, 1)
            results['billing'] = {
                **raw_bill,
                'agent_name': 'Billing',
                'purpose': self.registered_agents['billing']['purpose'],
                'status': 'warning' if raw_bill.get('is_provisional') else 'passed',
                'processing_method': self.registered_agents['billing']['processing_method'],
                'output': raw_bill,
                'execution_time_ms': ms,
            }
            execution_log['billing'] = {
                'ran': True,
                'status': 'executed',
                'reason': f"Calculated estimated payout: ₹{raw_bill.get('estimated_payout', 0):,.2f} ({raw_bill.get('calculation_mode')}).",
            }
            db.save_agent_result(claim_id, 'billing', results['billing'])
        except ValidationError as ve:
            logger.warning(f"[Controller] Billing validation error: {ve}")
            errors.append(f"Billing validation error: {ve}")
            results['billing'] = {
                'agent_name': 'Billing',
                'status': 'failed',
                'estimated_payout': 0.0,
                'estimated_payout_paise': 0,
                'eligible_amount': 0.0,
                'deductible': 0.0,
                'findings': [f"Validation error: {ve}"],
                'output': {'error': str(ve)},
            }
            execution_log['billing'] = {'ran': False, 'status': 'failed', 'reason': str(ve)}
            db.save_agent_result(claim_id, 'billing', results['billing'])
        except Exception as e:
            logger.error(f"[Controller] Billing error: {e}", exc_info=True)
            errors.append(f"Billing error: {e}")
            results['billing'] = {
                'agent_name': 'Billing',
                'status': 'failed',
                'estimated_payout': 0.0,
                'estimated_payout_paise': 0,
                'eligible_amount': 0.0,
                'findings': [str(e)],
                'output': {'error': str(e)},
            }
            execution_log['billing'] = {'ran': False, 'status': 'failed', 'reason': str(e)}
            db.save_agent_result(claim_id, 'billing', results['billing'])

        # ── 6. FRAUD AND ANOMALY DETECTION ───────────────────────────────────
        t0 = time.perf_counter()
        try:
            raw_anom = self.anomaly_agent.analyze(
                claim,
                policy_result=results.get('policy', {}),
                billing_result=results.get('billing', {}),
                all_claims=all_claims,
                document_result=results.get('document', {}),
            )
            ms = round((time.perf_counter() - t0) * 1000, 1)
            risk_level = raw_anom.get('risk_level', 'low')
            risk_score = raw_anom.get('risk_score', 0)
            flags = raw_anom.get('flags', [])
            anom_findings = [f"Risk profile: {risk_level.upper()} (Score: {risk_score}/100)."]
            anom_findings.extend(flags if flags else ["No consistency or duplicate anomalies detected."])

            results['anomaly'] = {
                **raw_anom,
                'agent_name': 'Fraud and Anomaly Detection',
                'purpose': self.registered_agents['anomaly']['purpose'],
                'status': 'flagged' if risk_level == 'high' else ('warning' if risk_level == 'medium' else 'passed'),
                'processing_method': self.registered_agents['anomaly']['processing_method'],
                'findings': anom_findings,
                'output': raw_anom,
                'execution_time_ms': ms,
            }
            execution_log['anomaly'] = {'ran': True, 'status': 'executed', 'reason': anom_findings[0]}
            db.save_agent_result(claim_id, 'anomaly', results['anomaly'])
        except Exception as e:
            logger.error(f"[Controller] Anomaly error: {e}", exc_info=True)
            errors.append(f"Anomaly error: {e}")
            results['anomaly'] = {
                'agent_name': 'Fraud and Anomaly Detection',
                'status': 'failed',
                'risk_level': 'unknown',
                'flags': [],
                'findings': [str(e)],
                'output': {'error': str(e)},
            }
            execution_log['anomaly'] = {'ran': False, 'status': 'failed', 'reason': str(e)}
            db.save_agent_result(claim_id, 'anomaly', results['anomaly'])

        # ── 7. CLAIM ASSESSMENT ──────────────────────────────────────────────
        t0 = time.perf_counter()
        try:
            raw_ass = self.assessment_agent.analyze(
                claim,
                classification_result=results.get('classification', {}),
                document_result=results.get('document', {}),
                policy_result=results.get('policy', {}),
                domain_result=results.get('domain', {}),
                billing_result=results.get('billing', {}),
                anomaly_result=results.get('anomaly', {}),
                execution_errors=errors,
            )
            ms = round((time.perf_counter() - t0) * 1000, 1)
            decision = raw_ass.get('decision', 'review')
            ass_status = 'passed' if decision in ('approve', 'partial_approve') else ('flagged' if decision == 'reject' else 'warning')
            ass_findings = [
                f"Recommendation: {raw_ass.get('decision_label')} ({raw_ass.get('confidence_label')}).",
                raw_ass.get('recommended_action', ''),
            ]
            results['assessment'] = {
                **raw_ass,
                'agent_name': 'Claim Assessment',
                'purpose': self.registered_agents['assessment']['purpose'],
                'status': ass_status,
                'processing_method': self.registered_agents['assessment']['processing_method'],
                'findings': ass_findings,
                'output': raw_ass,
                'execution_time_ms': ms,
            }
            execution_log['assessment'] = {'ran': True, 'status': 'executed', 'reason': ass_findings[0]}
            db.save_agent_result(claim_id, 'assessment', results['assessment'])
        except Exception as e:
            logger.error(f"[Controller] Assessment error: {e}", exc_info=True)
            errors.append(f"Assessment error: {e}")
            results['assessment'] = {
                'agent_name': 'Claim Assessment',
                'status': 'failed',
                'decision': 'review',
                'decision_label': 'REQUIRE MANUAL REVIEW',
                'reasons': [str(e)],
                'findings': [str(e)],
                'output': {'error': str(e)},
            }
            execution_log['assessment'] = {'ran': False, 'status': 'failed', 'reason': str(e)}
            db.save_agent_result(claim_id, 'assessment', results['assessment'])

        analysis_complete = (len(errors) == 0) and all(v.get('status') == 'executed' for v in execution_log.values())
        execution_summary = {
            'total_agents_registered': len(self.registered_agents),
            'agents_executed_count': sum(1 for v in execution_log.values() if v.get('status') == 'executed'),
            'agents_skipped_count': sum(1 for v in execution_log.values() if v.get('status') == 'skipped'),
            'agents_failed_count': sum(1 for v in execution_log.values() if v.get('status') == 'failed'),
            'analysis_complete': analysis_complete,
            'execution_log': execution_log,
        }
        db.save_agent_result(claim_id, '_execution_summary', execution_summary)
        results['_execution_summary'] = execution_summary

        ass_out = results.get('assessment', {})
        risk_lvl = results.get('anomaly', {}).get('risk_level', 'unknown')
        cov_outcome = results.get('policy', {}).get('coverage_outcome', 'NEEDS MORE INFORMATION')
        bill_out = results.get('billing', {})
        est_paise = int(bill_out.get('estimated_payout_paise') or to_paise(bill_out.get('estimated_payout') or 0))
        ded_paise = int(bill_out.get('deductible_paise') or to_paise(bill_out.get('deductible') or 0))
        pol_version = results.get('policy', {}).get('policy_version')
        model_ver = results.get('classification', {}).get('model_version') or ''

        if not analysis_complete:
            new_status = 'under_review'
        elif risk_lvl == 'high' or ass_out.get('decision') == 'reject':
            new_status = 'flagged'
        elif ass_out.get('decision') in ('approve', 'partial_approve'):
            new_status = 'analyzed'
        elif ass_out.get('decision') == 'request_more_info':
            new_status = 'pending_info'
        else:
            new_status = 'under_review'

        db.update_claim_analysis_output(
            claim_id=claim_id,
            status=new_status,
            risk_level=risk_lvl,
            coverage_outcome=cov_outcome,
            estimated_payout_paise=est_paise,
            deductible_paise=ded_paise,
            policy_version=pol_version,
            model_version=model_ver,
            analysis_complete=analysis_complete,
        )

        # Fetch new analysis_version for recommendation
        refreshed = db.get_claim_by_id(claim_id)
        av = refreshed.get('analysis_version', 1) if refreshed else 1
        recommendation = {
            'decision': ass_out.get('decision', 'review'),
            'confidence_score': ass_out.get('confidence_score', 0.0),
            'reasons': ass_out.get('reasons', []),
            'summary': ass_out.get('summary', ''),
            'ai_used': ass_out.get('ai_used', False),
            'analysis_version': av,
            'model_version': model_ver,
        }
        db.save_recommendation(claim_id, recommendation)

        return {
            'success': True,
            'claim_id': claim_id,
            'claim_number': claim.get('claim_number'),
            'registered_agents_count': len(self.registered_agents),
            'agents_run': [k for k, v in execution_log.items() if v.get('ran')],
            'agents_skipped': [k for k, v in execution_log.items() if v.get('status') == 'skipped'],
            'agents_failed': [k for k, v in execution_log.items() if v.get('status') == 'failed'],
            'execution_summary': execution_summary,
            'agent_results': results,
            'recommendation': recommendation,
            'new_status': new_status,
            'risk_level': risk_lvl,
            'coverage_outcome': cov_outcome,
            'estimated_payout': bill_out.get('estimated_payout', 0.0),
            'errors': errors,
            'analysis_complete': analysis_complete,
            'analysis_version': av,
            'model_version': model_ver,
        }
