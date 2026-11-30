"""
Comprehensive Feature Test Suite for InsurAI Multi-Agent Claim Assistant
Tests all 10 required acceptance scenarios:
1. Valid covered claim
2. Excluded event
3. Expired policy
4. Missing policy
5. Missing required document
6. Pending airline refund
7. Partial reimbursement
8. Deductible, co-pay and coverage-limit calculations
9. Editing a claim and verifying re-analysis uses new data
10. Preventing a stale analysis from appearing current
"""

import os
import sys
import json
import logging
from datetime import datetime

# Setup logging
logging.basicConfig(level=logging.INFO, format='%(levelname)s: %(message)s')
logger = logging.getLogger('TestFeatures')

# Ensure backend path is in sys.path
backend_dir = os.path.dirname(os.path.abspath(__file__))
if backend_dir not in sys.path:
    sys.path.insert(0, backend_dir)

import database as db
from controller import ClaimController
from agents.policy_agent import PolicyAgent
from agents.billing_agent import BillingAgent


def run_all_feature_tests():
    logger.info("=" * 70)
    logger.info(" STARTING COMPREHENSIVE INSURAI FEATURE ACCEPTANCE TESTS")
    logger.info("=" * 70)

    # Initialize DB
    db.init_db()
    controller = ClaimController()
    policy_agent = PolicyAgent()
    billing_agent = BillingAgent()

    passed_tests = []
    failed_tests = []

    def record_result(name, passed, message=""):
        if passed:
            passed_tests.append(name)
            logger.info(f"✅ PASS: {name} - {message}")
        else:
            failed_tests.append((name, message))
            logger.error(f"❌ FAIL: {name} - {message}")

    # ── TEST 1: A Valid Covered Claim ─────────────────────────────────────────
    try:
        claim_data = {
            'policy_number': 'POL-HEALTH-001',
            'insurance_type': 'Health',
            'claim_category': 'Hospitalization',
            'incident_date': '2024-05-10',
            'claimed_amount': 45000.0,
            'description': 'Emergency appendectomy surgery and inpatient hospitalization.',
            'documents': [{'id': 1, 'document_type': 'Hospital Bill / Invoice'}]
        }
        res = policy_agent.analyze(claim_data)
        billing = billing_agent.analyze(claim_data, res)

        is_cov = (res.get('coverage_outcome') == 'COVERED' and res.get('is_covered') is True)
        has_clause = bool(res.get('rule_clause_used'))
        payout_valid = billing.get('estimated_payout', 0) > 0

        if is_cov and has_clause and payout_valid:
            record_result("1. Valid Covered Claim", True, f"Outcome={res['coverage_outcome']}, Clause='{res['rule_clause_used']}', Payout=₹{billing['estimated_payout']:,.2f}")
        else:
            record_result("1. Valid Covered Claim", False, f"Outcome: {res.get('coverage_outcome')}, Payout: {billing.get('estimated_payout')}")
    except Exception as e:
        record_result("1. Valid Covered Claim", False, str(e))

    # ── TEST 2: An Excluded Event ─────────────────────────────────────────────
    try:
        claim_data = {
            'policy_number': 'POL-HEALTH-001',
            'insurance_type': 'Health',
            'claim_category': 'Hospitalization',
            'incident_date': '2024-05-10',
            'claimed_amount': 75000.0,
            'description': 'Patient underwent elective cosmetic surgery and rhinoplasty.',
            'documents': [{'id': 1, 'document_type': 'Hospital Bill'}]
        }
        res = policy_agent.analyze(claim_data)
        billing = billing_agent.analyze(claim_data, res)

        is_not_cov = (res.get('coverage_outcome') == 'NOT COVERED')
        exc_flag = res.get('exclusion_triggered') is True
        payout_zero = (billing.get('estimated_payout', 0) == 0.0)
        has_clause = '4.1' in res.get('rule_clause_used', '') or 'Exclusion' in res.get('rule_clause_used', '')

        if is_not_cov and exc_flag and payout_zero and has_clause:
            record_result("2. Excluded Event", True, f"Outcome={res['coverage_outcome']}, Clause='{res['rule_clause_used']}', Payout=₹0.00")
        else:
            record_result("2. Excluded Event", False, f"Outcome: {res.get('coverage_outcome')}, ExcFlag: {exc_flag}, Payout: {billing.get('estimated_payout')}")
    except Exception as e:
        record_result("2. Excluded Event", False, str(e))

    # ── TEST 3: An Expired Policy ─────────────────────────────────────────────
    try:
        claim_data = {
            'policy_number': 'POL-EXPIRED-999',
            'insurance_type': 'Health',
            'claim_category': 'Hospitalization',
            'incident_date': '2024-05-10',
            'claimed_amount': 30000.0,
            'description': 'Inpatient treatment for acute fever.',
            'documents': [{'id': 1, 'document_type': 'Hospital Bill'}]
        }
        res = policy_agent.analyze(claim_data)

        is_not_cov = (res.get('coverage_outcome') == 'NOT COVERED')
        clause_expiry = ('Expiry' in res.get('rule_clause_used', '') or 'Status' in res.get('rule_clause_used', ''))

        if is_not_cov and clause_expiry:
            record_result("3. Expired Policy", True, f"Outcome={res['coverage_outcome']}, Clause='{res['rule_clause_used']}'")
        else:
            record_result("3. Expired Policy", False, f"Outcome: {res.get('coverage_outcome')}, Clause: {res.get('rule_clause_used')}")
    except Exception as e:
        record_result("3. Expired Policy", False, str(e))

    # ── TEST 4: A Missing Policy ──────────────────────────────────────────────
    try:
        claim_data = {
            'policy_number': 'POL-NONEXISTENT-404',
            'insurance_type': 'Health',
            'claim_category': 'Hospitalization',
            'incident_date': '2024-05-10',
            'claimed_amount': 25000.0,
            'description': 'Hospital stay for fractured leg.',
            'documents': [{'id': 1, 'document_type': 'Hospital Bill'}]
        }
        res = policy_agent.analyze(claim_data)

        needs_info = (res.get('coverage_outcome') == 'NEEDS MORE INFORMATION')
        not_found = (res.get('policy_found') is False)
        missing_listed = len(res.get('missing_information', [])) > 0

        if needs_info and not_found and missing_listed:
            record_result("4. Missing Policy", True, f"Outcome={res['coverage_outcome']}, Missing={res['missing_information']}")
        else:
            record_result("4. Missing Policy", False, f"Outcome: {res.get('coverage_outcome')}, PolicyFound: {not_found}")
    except Exception as e:
        record_result("4. Missing Policy", False, str(e))

    # ── TEST 5: A Missing Required Document ───────────────────────────────────
    try:
        claim_data = {
            'policy_number': 'POL-HEALTH-001',
            'insurance_type': 'Health',
            'claim_category': 'Hospitalization',
            'incident_date': '2024-05-10',
            'claimed_amount': 40000.0,
            'description': 'Patient admitted to ICU with no documents provided.',
            'documents': []  # Zero documents
        }
        res = policy_agent.analyze(claim_data)
        billing = billing_agent.analyze(claim_data, res)

        needs_info = (res.get('coverage_outcome') == 'NEEDS MORE INFORMATION')
        doc_missing = any('document' in str(m).lower() for m in res.get('missing_information', []))

        if needs_info and doc_missing:
            record_result("5. Missing Required Document", True, f"Outcome={res['coverage_outcome']}, Clause='{res['rule_clause_used']}', Missing='{res['missing_information'][0]}'")
        else:
            record_result("5. Missing Required Document", False, f"Outcome: {res.get('coverage_outcome')}")
    except Exception as e:
        record_result("5. Missing Required Document", False, str(e))

    # ── TEST 6: A Pending Airline Refund ──────────────────────────────────────
    try:
        claim_data = {
            'policy_number': 'POL-TRAVEL-001',
            'insurance_type': 'Travel',
            'claim_category': 'Trip Cancellation',
            'incident_date': '2024-05-10',
            'claimed_amount': 35000.0,
            'other_reimbursements': 0.0,
            'airline_refund_status': 'pending',
            'description': 'Flight cancelled by carrier due to severe weather.',
            'documents': [{'id': 1, 'document_type': 'Flight Ticket'}]
        }
        res = policy_agent.analyze(claim_data)
        billing = billing_agent.analyze(claim_data, res)

        needs_info = (res.get('coverage_outcome') == 'NEEDS MORE INFORMATION')
        is_provisional = billing.get('is_provisional') is True
        refund_missing = any('airline' in str(m).lower() for m in res.get('missing_information', []))

        if needs_info and is_provisional and refund_missing:
            record_result("6. Pending Airline Refund", True, f"Outcome={res['coverage_outcome']}, Provisional={is_provisional}, Note='{billing['notes'][0]}'")
        else:
            record_result("6. Pending Airline Refund", False, f"Outcome: {res.get('coverage_outcome')}, Provisional: {is_provisional}")
    except Exception as e:
        record_result("6. Pending Airline Refund", False, str(e))

    # ── TEST 7: A Partial Reimbursement ───────────────────────────────────────
    try:
        # Full claimed 50,000, airline confirmed refund 20,000, deductible 2,000
        claim_data = {
            'policy_number': 'POL-TRAVEL-001',
            'insurance_type': 'Travel',
            'claim_category': 'Trip Cancellation',
            'incident_date': '2024-05-10',
            'claimed_amount': 50000.0,
            'supported_amount': 50000.0,
            'other_reimbursements': 20000.0,
            'airline_refund_status': 'confirmed',
            'description': 'Trip cancelled; airline refunded 20000 hotel/flight fees.',
            'documents': [{'id': 1, 'document_type': 'Tickets'}, {'id': 2, 'document_type': 'Airline Settlement'}]
        }
        res = policy_agent.analyze(claim_data)
        billing = billing_agent.analyze(claim_data, res)

        # Expected:
        # covered = 50,000
        # other_reimb = 20,000 -> net = 30,000
        # deductible = 2,000 -> net = 28,000
        # co-pay 0% -> estimated_payout = 28,000
        # claimant_resp = 50,000 - 28,000 - 20,000 = 2,000 (just the deductible)
        expected_payout = 28000.0
        expected_resp = 2000.0

        payout_ok = abs(billing.get('estimated_payout', 0) - expected_payout) < 0.01
        resp_ok = abs(billing.get('claimant_responsibility', 0) - expected_resp) < 0.01
        reimb_logged = any(adj.get('type') == 'Third-party reimbursement' for adj in billing.get('adjustments', []))

        if payout_ok and resp_ok and reimb_logged:
            record_result("7. Partial Reimbursement", True, f"Claimed=₹50,000, Refund=₹20,000, Deductible=₹2,000 -> Payout=₹{billing['estimated_payout']:,.2f}, ClaimantResp=₹{billing['claimant_responsibility']:,.2f}")
        else:
            record_result("7. Partial Reimbursement", False, f"Expected {expected_payout}, got {billing.get('estimated_payout')}")
    except Exception as e:
        record_result("7. Partial Reimbursement", False, str(e))

    # ── TEST 8: Deductible, Co-pay and Coverage-Limit Calculations ─────────────
    try:
        # Test Case A: Standard Health calculation
        # Sub-limit = 400,000, Deductible = 5,000, Co-pay = 10%
        # Claimed = 50,000 -> Covered = 50,000 -> Net after ded = 45,000 -> Co-pay 10% (4,500) -> Payout = 40,500
        policy_res_a = {
            'policy_found': True,
            'is_covered': True,
            'coverage_outcome': 'COVERED',
            'sub_limit_for_category': 400000.0,
            'remaining_limit': 450000.0,
            'deductible': 5000.0,
            'co_pay_percent': 10.0
        }
        claim_a = {'claimed_amount': 50000.0, 'supported_amount': 50000.0, 'documents': [{'id': 1}]}
        res_a = billing_agent.analyze(claim_a, policy_res_a)
        assert abs(res_a['estimated_payout'] - 40500.0) < 0.01, f"Expected 40500, got {res_a['estimated_payout']}"
        assert abs(res_a['claimant_responsibility'] - 9500.0) < 0.01, f"Expected 9500, got {res_a['claimant_responsibility']}"

        # Test Case B: Sub-limit Capping
        # Claimed = 500,000, Sub-limit = 400,000, Deductible = 5,000, Co-pay = 10%
        # Covered capped at 400,000 -> Deductible 5,000 -> 395,000 -> Co-pay 10% (39,500) -> Payout = 355,500
        claim_b = {'claimed_amount': 500000.0, 'supported_amount': 500000.0, 'documents': [{'id': 1}]}
        res_b = billing_agent.analyze(claim_b, policy_res_a)
        assert abs(res_b['estimated_payout'] - 355500.0) < 0.01, f"Expected 355500, got {res_b['estimated_payout']}"

        # Test Case C: Remaining Limit Cap
        # Calculated = 40,500, but remaining limit = 20,000 -> Payout capped at 20,000
        policy_res_c = dict(policy_res_a, remaining_limit=20000.0)
        res_c = billing_agent.analyze(claim_a, policy_res_c)
        assert abs(res_c['estimated_payout'] - 20000.0) < 0.01, f"Expected 20000, got {res_c['estimated_payout']}"

        # Test Case D: Non-negative payout guarantee
        # Deductible 5,000, Claimed 3,000 -> Payout = 0 (not negative)
        claim_d = {'claimed_amount': 3000.0, 'supported_amount': 3000.0, 'documents': [{'id': 1}]}
        res_d = billing_agent.analyze(claim_d, policy_res_a)
        assert res_d['estimated_payout'] == 0.0, f"Expected 0.0, got {res_d['estimated_payout']}"

        record_result("8. Deductible, Co-pay and Coverage-Limit Calculations", True, "All 4 mathematical constraints verified: standard arithmetic, sub-limit capping, remaining limit capping, non-negative clamping.")
    except Exception as e:
        record_result("8. Deductible, Co-pay and Coverage-Limit Calculations", False, str(e))

    # ── TEST 9: Editing a Claim and Verifying Re-Analysis Uses New Data ────────
    try:
        # Create a fresh claim
        initial_claim = {
            'customer_name': 'Test Claimant Nine',
            'contact_email': 'test9@example.com',
            'contact_phone': '9876543210',
            'insurance_type': 'Health',
            'claim_category': 'Hospitalization',
            'policy_number': 'POL-HEALTH-001',
            'incident_date': '2024-04-10',
            'claimed_amount': 20000.0,
            'description': 'Initial admission for seasonal viral infection.'
        }
        claim_id = db.create_claim(initial_claim)
        db.save_document(claim_id, 'Hospital Bill', 'bill1.pdf', 'stored_bill1.pdf', 1024, 'Hospital bill 20000')

        # Run initial analysis
        first_run = controller.run_analysis(claim_id)
        first_payout = first_run['agent_results']['billing']['estimated_payout']
        assert first_run['agent_results']['policy']['coverage_outcome'] == 'COVERED'

        # Now Edit the claim details: update claimed amount to 80,000
        update_data = {
            'claimed_amount': 80000.0,
            'supported_amount': 80000.0,
            'description': 'Updated surgery bills and revised ICU charges totaling 80000.'
        }
        db.update_claim(claim_id, update_data, audit_note="Revised hospitalization charges")

        # Verify claim was marked outdated
        updated_claim = db.get_claim_by_id(claim_id)
        assert updated_claim['is_outdated'] == 1, "Claim must be marked outdated after edit"
        assert updated_claim['claimed_amount'] == 80000.0

        # Re-run analysis
        second_run = controller.run_analysis(claim_id)
        second_payout = second_run['agent_results']['billing']['estimated_payout']

        # Verify new analysis used the updated data
        assert second_payout > first_payout, f"New payout ({second_payout}) must be larger than old payout ({first_payout})"
        fresh_claim = db.get_claim_by_id(claim_id)
        assert fresh_claim['is_outdated'] == 0, "Claim must be marked fresh (is_outdated=0) after re-analysis"

        record_result("9. Editing a Claim and Verifying Re-Analysis Uses New Data", True, f"Initial payout: ₹{first_payout:,.2f} -> Updated payout: ₹{second_payout:,.2f}. Analysis refreshed successfully.")
    except Exception as e:
        record_result("9. Editing a Claim and Verifying Re-Analysis Uses New Data", False, str(e))

    # ── TEST 10: Preventing a Stale Analysis from Appearing Current ───────────
    try:
        # Create a fresh claim
        claim_data = {
            'customer_name': 'Test Claimant Ten',
            'insurance_type': 'Motor',
            'claim_category': 'Accident',
            'policy_number': 'POL-MOTOR-001',
            'incident_date': '2024-05-10',
            'claimed_amount': 50000.0,
            'description': 'Front bumper and radiator collision damage.'
        }
        claim_id = db.create_claim(claim_data)
        db.save_document(claim_id, 'Repair Estimate', 'estimate.pdf', 'stored_est.pdf', 2048, 'Repair 50000')

        # Run analysis -> Fresh
        controller.run_analysis(claim_id)
        c1 = db.get_claim_by_id(claim_id)
        assert c1['is_outdated'] == 0, "Claim should be fresh after initial run"

        # Edit claim -> Outdated
        db.update_claim(claim_id, {'claimed_amount': 95000.0}, audit_note="Amended collision damage estimate")
        c2 = db.get_claim_by_id(claim_id)
        assert c2['is_outdated'] == 1, "Claim must immediately register is_outdated=1"

        # Check analysis history was archived with is_stale=1
        history = db.get_analysis_history(claim_id)
        assert len(history) >= 1, "Past analysis must be archived in history table"
        assert history[0]['is_stale'] == 1, "Archived analysis must be flagged as stale"

        # Verify audit history
        audits = db.get_claim_audits(claim_id)
        assert len(audits) >= 1, "Audit record must exist"
        assert 'claimed_amount' in audits[0]['changed_fields'], "Audit must log changed claimed_amount field"

        record_result("10. Preventing a Stale Analysis from Appearing Current", True, f"Outdated flag asserted, history archived (v{history[0]['version']} is_stale=1), audit diff logged.")
    except Exception as e:
        record_result("10. Preventing a Stale Analysis from Appearing Current", False, str(e))

    # ── Summary Report ────────────────────────────────────────────────────────
    logger.info("=" * 70)
    logger.info(f" FEATURE TEST RESULTS: {len(passed_tests)} / 10 PASSED")
    if failed_tests:
        logger.error(f" {len(failed_tests)} TEST(S) FAILED:")
        for name, err in failed_tests:
            logger.error(f"   • {name}: {err}")
    else:
        logger.info(" ALL 10 FEATURE ACCEPTANCE SCENARIOS PASSED WITH 100% SUCCESS!")
    logger.info("=" * 70)

    return len(failed_tests) == 0


if __name__ == '__main__':
    success = run_all_feature_tests()
    sys.exit(0 if success else 1)
