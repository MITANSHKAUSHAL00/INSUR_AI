"""
Tests for Policy Verification Agent, Document Verification Agent, and Anomaly Agent.
Covers cases 31–43 plus negation-aware exclusions and corrupted PDF handling.
"""

from datetime import date, timedelta
from agents.policy_agent import PolicyAgent
from agents.document_agent import DocumentAgent
from agents.anomaly_agent import AnomalyAgent


def test_case_31_32_33_policy_dates_and_historical_term(isolated_db):
    agent = PolicyAgent()
    docs = [{'id': 1, 'doc_type': 'Hospital Bill', 'file_size': 1024, 'is_valid': True}]

    # Case 31: Expired policy at incident date (POL-EXPIRED-999 expired 2023-01-01)
    r_exp = agent.analyze({
        'policy_number': 'POL-EXPIRED-999',
        'insurance_type': 'Health',
        'claim_category': 'Hospitalization',
        'incident_date': '2024-05-10',
        'claimed_amount': 30000,
        'description': 'Hospital admission for fever.',
    }, documents=docs)
    assert r_exp['coverage_outcome'] == 'NOT COVERED'
    assert r_exp['is_covered'] is False

    # Case 32: Incident within a historical policy term (POL-HEALTH-001 was 2024-01-01..2025-12-31)
    r_hist = agent.analyze({
        'policy_number': 'POL-HEALTH-001',
        'insurance_type': 'Health',
        'claim_category': 'Hospitalization',
        'incident_date': '2024-10-01',
        'claimed_amount': 50000,
        'description': 'Emergency appendectomy inpatient care.',
    }, documents=docs)
    assert r_hist['coverage_outcome'] == 'COVERED'
    assert r_hist['is_covered'] is True

    # Case 33: Incident before policy commencement (POL-HEALTH-DEMO-2026 starts 2026-01-01)
    r_pre = agent.analyze({
        'policy_number': 'POL-HEALTH-DEMO-2026',
        'insurance_type': 'Health',
        'claim_category': 'Hospitalization',
        'incident_date': '2025-12-15',
        'claimed_amount': 50000,
        'description': 'Hospitalization prior to inception.',
    }, documents=docs)
    assert r_pre['coverage_outcome'] == 'NOT COVERED'
    assert 'precedes policy commencement' in r_pre['explanation']


def test_case_34_exact_waiting_period_boundary(isolated_db):
    agent = PolicyAgent()
    docs = [{'id': 1, 'doc_type': 'Hospital Bill', 'file_size': 1024, 'is_valid': True}]
    # POL-WAITING-90D starts 2024-11-01, waiting_period_days = 90 -> boundary = 2024-11-01 + 90d = 2025-01-30
    # Day 89 (2025-01-29) -> NOT COVERED
    r_89 = agent.analyze({
        'policy_number': 'POL-WAITING-90D',
        'insurance_type': 'Health',
        'claim_category': 'Hospitalization',
        'incident_date': '2025-01-29',
        'claimed_amount': 40000,
        'description': 'Planned inpatient hospital stay for knee pain.',
    }, documents=docs)
    assert r_89['coverage_outcome'] == 'NOT COVERED'
    assert 'Waiting Period' in r_89['rule_clause_used']

    # Day 90 (2025-01-30) -> COVERED
    r_90 = agent.analyze({
        'policy_number': 'POL-WAITING-90D',
        'insurance_type': 'Health',
        'claim_category': 'Hospitalization',
        'incident_date': '2025-01-30',
        'claimed_amount': 40000,
        'description': 'Planned inpatient hospital stay for knee pain.',
    }, documents=docs)
    assert r_90['coverage_outcome'] == 'COVERED'


def test_case_35_36_37_future_date_missing_policy_wrong_category(isolated_db):
    agent = PolicyAgent()
    docs = [{'id': 1, 'doc_type': 'Hospital Bill', 'file_size': 1024, 'is_valid': True}]

    # Case 35: Future incident date
    tomorrow = (date.today() + timedelta(days=5)).isoformat()
    r_fut = agent.analyze({
        'policy_number': 'POL-HEALTH-DEMO-2026',
        'insurance_type': 'Health',
        'claim_category': 'Hospitalization',
        'incident_date': tomorrow,
        'claimed_amount': 20000,
        'description': 'Future date test.',
    }, documents=docs)
    assert r_fut['coverage_outcome'] == 'NOT COVERED'
    assert r_fut['is_covered'] is False

    # Case 36: Missing policy (no POL-GENERAL substitution)
    r_miss = agent.analyze({
        'policy_number': 'POL-DOES-NOT-EXIST',
        'insurance_type': 'Health',
        'claim_category': 'Hospitalization',
        'incident_date': '2026-05-10',
        'claimed_amount': 20000,
        'description': 'Hospitalization claim.',
    }, documents=docs)
    assert r_miss['policy_found'] is False
    assert r_miss['coverage_outcome'] == 'NEEDS MORE INFORMATION'
    assert r_miss['is_covered'] is False

    # Case 37: Wrong insurance category / type
    r_wrong = agent.analyze({
        'policy_number': 'POL-MOTOR-DEMO-2026',
        'insurance_type': 'Health',
        'claim_category': 'Hospitalization',
        'incident_date': '2026-05-10',
        'claimed_amount': 20000,
        'description': 'Health claim submitted against a motor policy.',
    }, documents=docs)
    assert r_wrong['coverage_outcome'] == 'NOT COVERED'


def test_case_38_39_confirmed_vs_negated_exclusion(isolated_db):
    agent = PolicyAgent()
    docs = [{'id': 1, 'doc_type': 'Hospital Bill', 'file_size': 1024, 'is_valid': True}]

    # Case 38: Confirmed exclusion
    r_conf = agent.analyze({
        'policy_number': 'POL-HEALTH-DEMO-2026',
        'insurance_type': 'Health',
        'claim_category': 'Surgery',
        'incident_date': '2026-06-10',
        'claimed_amount': 90000,
        'description': 'Patient underwent elective cosmetic surgery and rhinoplasty.',
    }, documents=docs)
    assert r_conf['coverage_outcome'] == 'NOT COVERED'
    assert r_conf['exclusion_triggered'] is True

    # Case 39: Negated exclusion keyword must NOT trigger exclusion
    r_neg = agent.analyze({
        'policy_number': 'POL-HEALTH-DEMO-2026',
        'insurance_type': 'Health',
        'claim_category': 'Surgery',
        'incident_date': '2026-06-10',
        'claimed_amount': 90000,
        'description': 'Emergency reconstructive nasal septum surgery after accident. No cosmetic surgery was performed.',
    }, documents=docs)
    assert r_neg['coverage_outcome'] == 'COVERED'
    assert r_neg['exclusion_triggered'] is False
    assert 'cosmetic surgery' in r_neg['negated_exclusions']


def test_case_40_41_42_documents_missing_corrupted_and_duplicates(isolated_db, tmp_path):
    doc_agent = DocumentAgent()

    # Case 40: Missing documents -> missing status, not fraud
    r_empty = doc_agent.analyze({'insurance_type': 'Health', 'claim_category': 'Hospitalization'}, [])
    assert r_empty['overall_status'] == 'missing'
    assert len(r_empty['missing_documents']) > 0

    # Case 41: Empty / corrupted PDF disguised with valid filename must NOT satisfy checklist
    bad_pdf = tmp_path / "hospital_bill_itemized.pdf"
    bad_pdf.write_bytes(b"NOT A REAL PDF FILE CORRUPTED BYTES")
    zero_pdf = tmp_path / "discharge_summary.pdf"
    zero_pdf.write_bytes(b"")

    r_bad = doc_agent.analyze(
        {'insurance_type': 'Health', 'claim_category': 'Hospitalization'},
        [
            {'original_filename': 'hospital_bill_itemized.pdf', 'file_size': bad_pdf.stat().st_size, 'upload_path': str(bad_pdf)},
            {'original_filename': 'discharge_summary.pdf', 'file_size': 0, 'upload_path': str(zero_pdf)},
        ],
    )
    assert r_bad['all_files_valid'] is False
    assert r_bad['valid_documents_count'] == 0
    assert r_bad['overall_status'] == 'invalid'
    assert len(r_bad['present_documents']) == 0

    # Case 42: Duplicate real PDFs detected via SHA-256
    from conftest import make_test_pdf_bytes
    p1 = tmp_path / "hospital_bill.pdf"
    p1.write_bytes(make_test_pdf_bytes("CityCare Hospital Itemized Bill Invoice Total Rs 85000"))

    p2 = tmp_path / "duplicate_copy.pdf"
    p2.write_bytes(p1.read_bytes())

    r_dup = doc_agent.analyze(
        {'insurance_type': 'Health', 'claim_category': 'Hospitalization'},
        [
            {'original_filename': 'hospital_bill.pdf', 'file_size': p1.stat().st_size, 'upload_path': str(p1), 'extracted_text': 'Hospital Bill Invoice Total 85000'},
            {'original_filename': 'duplicate_copy.pdf', 'file_size': p2.stat().st_size, 'upload_path': str(p2), 'extracted_text': 'Hospital Bill Invoice Total 85000'},
        ],
    )
    assert len(r_dup['duplicate_hashes']) == 1
    assert r_dup['documents_validated'][0]['verification_state'] == 'content_recognized'


def test_case_43_duplicate_claims_and_deductible_exceeding_claim_not_fraud(isolated_db):
    anom = AnomalyAgent()
    pol_ok = {'policy_found': True, 'policy_type': 'Health', 'policyholder_match': True}

    # Deductible exceeding claim -> ₹0 payout, NOT flagged as fraud!
    r_small = anom.analyze(
        {
            'id': 999,
            'claim_number': 'CLM-TEST-SMALL',
            'customer_name': 'Normal Customer',
            'insurance_type': 'Health',
            'policy_number': 'POL-HEALTH-DEMO-2026',
            'incident_date': '2026-06-01',
            'claimed_amount': 3000.0,
            'description': 'Outpatient clinic visit and blood test.',
        },
        policy_result=pol_ok,
        billing_result={'estimated_payout': 0.0, 'deductible': 5000.0},
        all_claims=[],
    )
    assert r_small['risk_level'] == 'low'
    assert not any('deductible' in f.lower() for f in r_small['flags'])

    # Duplicate claim indicator
    existing = [{
        'id': 10,
        'claim_number': 'CLM-2026-0010',
        'customer_name': 'Ravi Verma',
        'insurance_type': 'Motor',
        'incident_date': '2026-06-01',
    }]
    r_dup = anom.analyze(
        {
            'id': 11,
            'claim_number': 'CLM-2026-0011',
            'customer_name': 'Ravi Verma',
            'insurance_type': 'Motor',
            'policy_number': 'POL-MOTOR-DEMO-2026',
            'incident_date': '2026-06-01',
            'claimed_amount': 45000.0,
            'description': 'Rear bumper collision repair estimate.',
        },
        policy_result={'policy_found': True, 'policy_type': 'Motor', 'policyholder_match': True},
        billing_result={'estimated_payout': 35000.0},
        all_claims=existing,
    )
    assert any('duplicate' in f.lower() for f in r_dup['flags'])
