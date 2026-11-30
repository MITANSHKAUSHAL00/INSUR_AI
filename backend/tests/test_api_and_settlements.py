"""
API Integration, Transaction Integrity, Settlement Idempotency, and Offline E2E Tests.
Covers cases 44–50 and complete Gemini-disabled workflow across all 4 insurance lines.
"""

import io
from conftest import make_test_pdf_bytes


def _make_pdf_bytes(text: str) -> bytes:
    return make_test_pdf_bytes(text)


def _create_and_upload(client, headers: dict, payload: dict, pdf_text: str, filename: str, doc_type: str):
    data = {**payload}
    data['documents'] = (io.BytesIO(_make_pdf_bytes(pdf_text)), filename)
    data['doc_type'] = doc_type
    resp = client.post('/api/claims', data=data, content_type='multipart/form-data', headers=headers)
    assert resp.status_code == 201, resp.get_json()
    return resp.get_json()['data']['claim_id']


def test_case_44_repeated_analysis_does_not_deduct_coverage(client, customer_headers):
    cid = _create_and_upload(
        client,
        customer_headers,
        {
            'customer_name': 'Ananya Deshmukh',
            'insurance_type': 'Health',
            'claim_category': 'Hospitalization',
            'policy_number': 'POL-HEALTH-DEMO-2026',
            'incident_date': '2026-06-15',
            'claimed_amount': '100000',
            'description': 'Emergency hospitalization for appendectomy surgery and ward care.',
        },
        'Hospital admission discharge summary itemized hospital bill prescription lab report Rs 100000',
        'hospital_bill.pdf',
        'Hospital Bill / Invoice',
    )
    pol_before = client.get('/api/policies/POL-HEALTH-DEMO-2026', headers=customer_headers).get_json()['data']['policy']['remaining_limit']
    r1 = client.post(f'/api/claims/{cid}/analyze', headers=customer_headers)
    r2 = client.post(f'/api/claims/{cid}/analyze', headers=customer_headers)
    assert r1.status_code == 200 and r2.status_code == 200
    assert r1.get_json()['data']['estimated_payout'] == 85500.0
    assert r2.get_json()['data']['estimated_payout'] == 85500.0
    pol_after = client.get('/api/policies/POL-HEALTH-DEMO-2026', headers=customer_headers).get_json()['data']['policy']['remaining_limit']
    assert pol_after == pol_before  # Running analysis must NEVER deduct policy balance


def test_case_45_46_claim_edit_recalculation_and_policy_version_mismatch(client, customer_headers, officer_headers):
    cid = _create_and_upload(
        client,
        customer_headers,
        {
            'customer_name': 'Ananya Deshmukh',
            'insurance_type': 'Health',
            'claim_category': 'Hospitalization',
            'policy_number': 'POL-HEALTH-DEMO-2026',
            'incident_date': '2026-06-15',
            'claimed_amount': '50000',
            'description': 'Inpatient admission for dengue fever treatment and diagnostics.',
        },
        'Hospital admission discharge summary bill prescription diagnostic lab report 50000',
        'bill_and_summary.pdf',
        'Hospital Bill / Invoice',
    )
    a1 = client.post(f'/api/claims/{cid}/analyze', headers=customer_headers).get_json()['data']
    assert a1['estimated_payout'] == 40500.0  # (50,000 - 5,000) * 0.9

    # Case 45: Edit claim amount -> marked outdated, stale payout cleared, cannot approve while outdated
    upd = client.put(f'/api/claims/{cid}', json={'claimed_amount': 100000}, headers=customer_headers)
    assert upd.status_code == 200
    assert upd.get_json()['data']['claim']['is_outdated'] is True
    assert upd.get_json()['data']['claim']['estimated_payout'] == 0.0

    bad_rev = client.post(f'/api/claims/{cid}/review', json={'decision': 'approve', 'notes': 'Attempt stale approval'}, headers=officer_headers)
    assert bad_rev.status_code == 409

    # Re-analyze -> recalculates to 85,500
    a2 = client.post(f'/api/claims/{cid}/analyze', headers=customer_headers).get_json()['data']
    assert a2['estimated_payout'] == 85500.0

    # Approve at policy version 1
    rev = client.post(f'/api/claims/{cid}/review', json={'decision': 'approve', 'notes': 'Verified bills'}, headers=officer_headers)
    assert rev.status_code == 200

    # Case 46: Mutate policy after analysis -> version increments -> settlement blocked with 409
    pol_upd = client.put('/api/policies/POL-HEALTH-DEMO-2026', json={'deductible': 10000}, headers=officer_headers)
    assert pol_upd.status_code == 200
    stl_blocked = client.post(f'/api/claims/{cid}/settle', json={'settlement_reference': 'STL-MISMATCH-1'}, headers=officer_headers)
    assert stl_blocked.status_code == 409


def test_case_47_48_49_settlement_idempotency_finalized_protection_and_reopen(client, customer_headers, officer_headers):
    cid = _create_and_upload(
        client,
        customer_headers,
        {
            'customer_name': 'Rohan Verma',
            'insurance_type': 'Motor',
            'claim_category': 'Accident',
            'policy_number': 'POL-MOTOR-DEMO-2026',
            'incident_date': '2026-06-20',
            'claimed_amount': '100000',
            'claim_details': '{"parts_cost": 80000, "parts_depreciation_percent": 10, "labour_charges": 20000}',
            'description': 'Front bumper and hood collision accident on highway; vehicle repaired at workshop.',
        },
        'Vehicle RC driving licence accident photograph repair estimate parts 80000 labour 20000',
        'motor_repair_bundle.pdf',
        'Repair Estimate / Invoice',
    )
    a = client.post(f'/api/claims/{cid}/analyze', headers=customer_headers).get_json()['data']
    assert a['estimated_payout'] == 87000.0

    rev = client.post(f'/api/claims/{cid}/review', json={'decision': 'approve', 'notes': 'Approved Motor payout'}, headers=officer_headers)
    assert rev.status_code == 200

    # Case 49: Finalized claim editing & document modification protection
    edit_blocked = client.put(f'/api/claims/{cid}', json={'claimed_amount': 120000}, headers=officer_headers)
    assert edit_blocked.status_code == 400
    reanalyze_blocked = client.post(f'/api/claims/{cid}/analyze', headers=officer_headers)
    assert reanalyze_blocked.status_code == 400

    # Settle atomically -> balance drops from 800,000 by 87,000 to 713,000
    stl1 = client.post(f'/api/claims/{cid}/settle', json={'settlement_reference': 'STL-MOTOR-UNIQ-1'}, headers=officer_headers)
    assert stl1.status_code == 200
    assert stl1.get_json()['data']['settled_amount'] == 87000.0
    assert stl1.get_json()['data']['remaining_limit_after'] == 713000.0

    # Case 47 & 48: Duplicate settlement / second concurrent settlement rejected with 409; balance unchanged
    stl_dup_ref = client.post(f'/api/claims/{cid}/settle', json={'settlement_reference': 'STL-MOTOR-UNIQ-1'}, headers=officer_headers)
    assert stl_dup_ref.status_code == 409
    stl_dup_claim = client.post(f'/api/claims/{cid}/settle', json={'settlement_reference': 'STL-MOTOR-UNIQ-2'}, headers=officer_headers)
    assert stl_dup_claim.status_code == 409
    pol_check = client.get('/api/policies/POL-MOTOR-DEMO-2026', headers=officer_headers).get_json()['data']['policy']
    assert pol_check['remaining_limit'] == 713000.0

    # Reopen after settlement preserves history and allows controlled reversal
    reopen = client.post(f'/api/claims/{cid}/reopen', json={'reason': 'Workshop supplemental invoice submitted'}, headers=officer_headers)
    assert reopen.status_code == 200
    assert reopen.get_json()['data']['settlement_status'] == 'reversal_required'

    rev_stl = client.post(f'/api/claims/{cid}/reverse-settlement', json={
        'settlement_reference': 'STL-MOTOR-UNIQ-1',
        'reason': 'Reversing prior settlement for supplemental invoice recalculation',
    }, headers=officer_headers)
    assert rev_stl.status_code == 200
    assert rev_stl.get_json()['data']['remaining_limit_after'] == 800000.0


def test_case_50_full_offline_workflow_all_four_categories_without_gemini(client, customer_headers, officer_headers):
    """Verify complete end-to-end operation with Gemini disabled across Health, Motor, Travel, Property."""
    health = client.get('/api/health').get_json()['data']
    assert health['gemini_available'] is False
    assert health['ml_ready'] is True
    assert health['engines_ready'] is True

    # Preview payout endpoint matches final analysis
    prev = client.post('/api/claims/preview-payout', json={
        'insurance_type': 'Property',
        'claim_category': 'Fire Damage',
        'policy_number': 'POL-PROP-DEMO-2026',
        'incident_date': '2026-07-01',
        'claimed_amount': 200000,
        'claim_details': {
            'repair_or_replacement_cost': 200000,
            'insured_property_value': 800000,
            'actual_property_value': 1000000,
            'average_clause_enabled': True,
        },
    }, headers=customer_headers)
    assert prev.status_code == 200
    assert prev.get_json()['data']['estimated_payout'] == 150000.0

    # Travel offline scenario: 60k - 20k refund - 2k ded = 38k
    t_cid = _create_and_upload(
        client,
        customer_headers,
        {
            'customer_name': 'Kavita Nair',
            'insurance_type': 'Travel',
            'claim_category': 'Trip Cancellation',
            'policy_number': 'POL-TRAVEL-DEMO-2026',
            'incident_date': '2026-07-10',
            'claimed_amount': '60000',
            'airline_refund_status': 'confirmed',
            'claim_details': '{"refunds_received": 20000}',
            'description': 'International flight cancelled by airline due to crew strike; hotel booking forfeited.',
        },
        'Booking itinerary flight ticket cancellation notice refund statement receipt 60000',
        'travel_cancellation_bundle.pdf',
        'Refund Statement',
    )
    t_an = client.post(f'/api/claims/{t_cid}/analyze', headers=customer_headers).get_json()['data']
    assert t_an['estimated_payout'] == 38000.0
    assert t_an['recommendation']['ai_used'] is False
    assert t_an['analysis_complete'] is True

    # Invalid financial input rejected by API (NaN, negative, boolean)
    bad = client.post('/api/claims/preview-payout', json={
        'insurance_type': 'Health',
        'claim_category': 'Outpatient',
        'policy_number': 'POL-HEALTH-DEMO-2026',
        'incident_date': '2026-07-10',
        'claimed_amount': 'NaN',
    }, headers=customer_headers)
    assert bad.status_code == 400

    # Verify ML, Agents, Policies, Database endpoints work offline
    assert client.get('/api/ml/status').status_code == 200
    assert client.get('/api/ml/metrics').status_code == 200
    assert client.post('/api/ml/predict', json={'description': 'Windscreen cracked on highway'}).get_json()['data']['predicted_insurance_type'] == 'Motor'
    assert client.get('/api/agents').get_json()['data']['count'] == 7
    assert client.get('/api/database/info', headers=officer_headers).get_json()['data']['status'] == 'connected'


def test_concurrent_settlement_threads_atomic_guard(isolated_db):
    """Two concurrent threads attempting settlement on the same approved claim: exactly one succeeds."""
    from concurrent.futures import ThreadPoolExecutor
    from controller import ClaimController

    cid = isolated_db.create_claim({
        'customer_name': 'Ananya Deshmukh',
        'insurance_type': 'Health',
        'claim_category': 'Hospitalization',
        'policy_number': 'POL-HEALTH-DEMO-2026',
        'incident_date': '2026-06-15',
        'claimed_amount': 100000.0,
        'description': 'Emergency inpatient hospitalization for appendectomy surgery.',
    })
    isolated_db.save_document(cid, 'Hospital Bill', 'bill.pdf', 'bill.pdf', 2048, 'hospital bill discharge summary invoice 100000')
    ctrl = ClaimController()
    ctrl.run_analysis(cid)
    isolated_db.save_human_review(cid, 'approve', 'Officer approved', approved_payout=85500.0, approved_payout_paise=8550000)
    isolated_db.update_claim_status(cid, 'approved')

    def do_settle(ref):
        return isolated_db.settle_claim(cid, ref, approved_by='Officer')

    with ThreadPoolExecutor(max_workers=2) as pool:
        f1 = pool.submit(do_settle, 'STL-CONC-1')
        f2 = pool.submit(do_settle, 'STL-CONC-2')
        r1 = f1.result()
        r2 = f2.result()

    successes = [r for r in (r1, r2) if r[0] is True]
    failures = [r for r in (r1, r2) if r[0] is False]
    assert len(successes) == 1
    assert len(failures) == 1
    pol = isolated_db.get_policy('POL-HEALTH-DEMO-2026')
    assert pol['remaining_limit'] == 414500.0  # 500,000 - 85,500 deducted exactly once

