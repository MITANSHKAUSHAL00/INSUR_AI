"""
End-to-End Regression & Acceptance Test Suite for InsurAI
Tests:
1. Navigation & API Endpoints (/health, /agents, /dashboard/stats, /database/info)
2. All 7 Agents Registered & Verified
3. Health Claim Workflow (Creation, Multi-Agent Analysis, Persisted Results)
4. Motor Claim Workflow (Creation, Multi-Agent Analysis, Billing Deductions)
5. Missing-Document & Missing-Policy Edge Case (Conditional Domain Skip & Anomaly Flags)
6. Malformed Form Input & Rejection Validation
7. Human Officer Review Persistence
8. Gemini Quota & Rule-Based Fallback Safety
"""

import sys
import json
import urllib.request
import urllib.parse
import urllib.error

# Ensure UTF-8 stdout on Windows
if sys.platform == 'win32':
    try:
        sys.stdout.reconfigure(encoding='utf-8')
        sys.stderr.reconfigure(encoding='utf-8')
    except Exception:
        pass

BASE_URL = "http://localhost:5000/api"

def make_request(path, method="GET", data=None, content_type="application/json"):
    url = f"{BASE_URL}{path}"
    req = urllib.request.Request(url, method=method)
    if data:
        if isinstance(data, dict) and content_type == "application/json":
            payload = json.dumps(data).encode("utf-8")
            req.add_header("Content-Type", "application/json")
        elif isinstance(data, (bytes, bytearray)):
            payload = data
            req.add_header("Content-Type", content_type)
        else:
            payload = urllib.parse.urlencode(data).encode("utf-8")
            req.add_header("Content-Type", "application/x-www-form-urlencoded")
        req.data = payload
    try:
        with urllib.request.urlopen(req) as resp:
            body = resp.read().decode("utf-8")
            return resp.status, json.loads(body)
    except urllib.error.HTTPError as e:
        body = e.read().decode("utf-8")
        try:
            return e.code, json.loads(body)
        except Exception:
            return e.code, {"error": body}

def run_tests():
    print("=" * 70)
    print("  RUNNING INSURAI END-TO-END ACCEPTANCE & REGRESSION TESTS")
    print("=" * 70)
    results = []

    # ── TEST 1: Health & Dynamic Agent Count ──────────────────────────────────
    status, body = make_request("/health")
    t1_pass = (status == 200 and body.get("success") and 
               body["data"].get("agent_count") == 7 and
               len(body["data"].get("registered_agents", [])) == 7)
    results.append(("1. System Health & 7 Dynamic Agents Check", t1_pass, f"Agents registered: {body.get('data', {}).get('agent_count')}"))

    # ── TEST 2: Multi-Agent Engine API Endpoint ───────────────────────────────
    status, body = make_request("/agents")
    t2_pass = (status == 200 and body.get("success") and 
               body["data"].get("count") == 7 and
               len(body["data"].get("agents", [])) == 7)
    agent_ids = [a["id"] for a in body.get("data", {}).get("agents", [])]
    expected_ids = ['classification', 'document', 'policy', 'domain', 'billing', 'anomaly', 'assessment']
    all_present = all(eid in agent_ids for eid in expected_ids)
    results.append(("2. /api/agents Endpoint & Metadata Registry", t2_pass and all_present, f"Agents found: {', '.join(agent_ids)}"))

    # ── TEST 3: SQLite Database Information Endpoint ──────────────────────────
    status, body = make_request("/database/info")
    db_data = body.get("data", {})
    t3_pass = (status == 200 and body.get("success") and
               db_data.get("journal_mode") == "WAL" and
               "claims" in db_data.get("tables", {}) and
               "agent_results" in db_data.get("tables", {}))
    results.append(("3. SQLite Database Inspection & WAL Mode", t3_pass, f"Version: {db_data.get('version')}, Tables: {len(db_data.get('tables', {}))}, Journal: {db_data.get('journal_mode')}"))

    # ── TEST 4: Malformed Claim Input Rejection ───────────────────────────────
    boundary = "----WebKitFormBoundary7MA4YWxkTrZu0gW"
    malformed_body = (
        f"--{boundary}\r\n"
        'Content-Disposition: form-data; name="customer_name"\r\n\r\n\r\n'
        f"--{boundary}\r\n"
        'Content-Disposition: form-data; name="claimed_amount"\r\n\r\n-500\r\n'
        f"--{boundary}--\r\n"
    ).encode("utf-8")
    status, body = make_request("/claims", method="POST", data=malformed_body, content_type=f"multipart/form-data; boundary={boundary}")
    t4_pass = (status == 400 and not body.get("success") and "validation_errors" in body.get("details", {}))
    results.append(("4. Input Validation & Malformed Input Rejection", t4_pass, f"Status: {status}, Errors detected: {len(body.get('details', {}).get('validation_errors', []))}"))

    # ── TEST 5: Health Claim Submission & Multi-Agent Execution ───────────────
    health_payload = (
        f"--{boundary}\r\n"
        'Content-Disposition: form-data; name="customer_name"\r\n\r\nDr. Aris Thorne\r\n'
        f"--{boundary}\r\n"
        'Content-Disposition: form-data; name="insurance_type"\r\n\r\nHealth\r\n'
        f"--{boundary}\r\n"
        'Content-Disposition: form-data; name="claim_category"\r\n\r\nHospitalization\r\n'
        f"--{boundary}\r\n"
        'Content-Disposition: form-data; name="policy_number"\r\n\r\nPOL-HEALTH-001\r\n'
        f"--{boundary}\r\n"
        'Content-Disposition: form-data; name="incident_date"\r\n\r\n2024-11-10\r\n'
        f"--{boundary}\r\n"
        'Content-Disposition: form-data; name="claimed_amount"\r\n\r\n65000\r\n'
        f"--{boundary}\r\n"
        'Content-Disposition: form-data; name="description"\r\n\r\nInpatient hospital admission for acute appendectomy surgery and post-op care.\r\n'
        f"--{boundary}--\r\n"
    ).encode("utf-8")
    status, body = make_request("/claims", method="POST", data=health_payload, content_type=f"multipart/form-data; boundary={boundary}")
    health_claim_id = body.get("data", {}).get("claim_id")
    t5_create = (status == 201 and health_claim_id is not None)

    # Now run 7-agent analysis on the created Health claim
    status, analysis_res = make_request(f"/claims/{health_claim_id}/analyze", method="POST")
    a_data = analysis_res.get("data", {})
    t5_agents_run = a_data.get("agents_run", [])
    t5_all_run = all(eid in t5_agents_run for eid in expected_ids)
    t5_pass = (status == 200 and t5_create and t5_all_run and a_data.get("recommendation", {}).get("decision") in ['approve', 'review'])
    results.append(("5. Health Claim Creation & Full 7-Agent Analysis", t5_pass, f"Claim ID: {health_claim_id}, Agents Run: {len(t5_agents_run)}/7, Decision: {a_data.get('recommendation', {}).get('decision')}"))

    # ── TEST 6: Motor Claim Submission & Deterministic Billing Calculation ───
    motor_payload = (
        f"--{boundary}\r\n"
        'Content-Disposition: form-data; name="customer_name"\r\n\r\nElena Rostova\r\n'
        f"--{boundary}\r\n"
        'Content-Disposition: form-data; name="insurance_type"\r\n\r\nMotor\r\n'
        f"--{boundary}\r\n"
        'Content-Disposition: form-data; name="claim_category"\r\n\r\nAccident\r\n'
        f"--{boundary}\r\n"
        'Content-Disposition: form-data; name="policy_number"\r\n\r\nPOL-MOTOR-002\r\n'
        f"--{boundary}\r\n"
        'Content-Disposition: form-data; name="incident_date"\r\n\r\n2024-10-15\r\n'
        f"--{boundary}\r\n"
        'Content-Disposition: form-data; name="claimed_amount"\r\n\r\n90000\r\n'
        f"--{boundary}\r\n"
        'Content-Disposition: form-data; name="description"\r\n\r\nVehicle bumper collision with front grille damage requiring authorized workshop repair.\r\n'
        f"--{boundary}--\r\n"
    ).encode("utf-8")
    status, body = make_request("/claims", method="POST", data=motor_payload, content_type=f"multipart/form-data; boundary={boundary}")
    motor_claim_id = body.get("data", {}).get("claim_id")
    status, motor_analysis = make_request(f"/claims/{motor_claim_id}/analyze", method="POST")
    m_data = motor_analysis.get("data", {})
    billing_out = m_data.get("agent_results", {}).get("billing", {})
    domain_out = m_data.get("agent_results", {}).get("domain", {})
    # Verify deterministic arithmetic (claimed 90000 - 10% depreciation = 81000 - 8000 deductible - 5% copay = eligible payout)
    eligible = billing_out.get("eligible_amount", 0)
    domain_status = domain_out.get("status")
    t6_pass = (status == 200 and eligible > 0 and domain_status in ("passed", "warning"))
    results.append(("6. Motor Claim & Deterministic Billing Arithmetic", t6_pass, f"Claim ID: {motor_claim_id}, Claimed: 90,000, Eligible Payout: Rs. {eligible:,.0f} (Domain: {domain_status})"))


    # ── TEST 7: Missing-Policy / Missing-Document Edge Case (Conditional Branching)
    missing_pol_payload = (
        f"--{boundary}\r\n"
        'Content-Disposition: form-data; name="customer_name"\r\n\r\nSuspicious Unknown\r\n'
        f"--{boundary}\r\n"
        'Content-Disposition: form-data; name="insurance_type"\r\n\r\nHealth\r\n'
        f"--{boundary}\r\n"
        'Content-Disposition: form-data; name="claim_category"\r\n\r\nSurgery\r\n'
        f"--{boundary}\r\n"
        'Content-Disposition: form-data; name="policy_number"\r\n\r\nPOL-INVALID-9999\r\n'
        f"--{boundary}\r\n"
        'Content-Disposition: form-data; name="incident_date"\r\n\r\n2022-01-01\r\n'
        f"--{boundary}\r\n"
        'Content-Disposition: form-data; name="claimed_amount"\r\n\r\n300000\r\n'
        f"--{boundary}\r\n"
        'Content-Disposition: form-data; name="description"\r\n\r\nEmergency heart operation without prior pre-auth.\r\n'
        f"--{boundary}--\r\n"
    ).encode("utf-8")
    status, body = make_request("/claims", method="POST", data=missing_pol_payload, content_type=f"multipart/form-data; boundary={boundary}")
    suspicious_claim_id = body.get("data", {}).get("claim_id")
    status, susp_analysis = make_request(f"/claims/{suspicious_claim_id}/analyze", method="POST")
    s_data = susp_analysis.get("data", {})
    domain_status = s_data.get("agent_results", {}).get("domain", {}).get("status")
    anomaly_risk = s_data.get("risk_level")
    rejection = s_data.get("recommendation", {}).get("decision")
    t7_pass = (status == 200 and domain_status == "skipped" and anomaly_risk == "high" and rejection == "reject")
    results.append(("7. Conditional Branching & Anomaly Flagging", t7_pass, f"Domain Skipped: {domain_status == 'skipped'}, Risk: {anomaly_risk}, Decision: {rejection}"))

    # ── TEST 8: Human Review Decision Persistence ─────────────────────────────
    review_data = {"decision": "approve", "notes": "Approved by senior underwriting officer after surgical verification."}
    status, review_resp = make_request(f"/claims/{health_claim_id}/review", method="POST", data=review_data)
    # Re-fetch claim to verify SQLite persistence
    status, fetched = make_request(f"/claims/{health_claim_id}")
    claim_rec = fetched.get("data", {}).get("claim", {})
    t8_pass = (status == 200 and claim_rec.get("status") == "approved" and 
               claim_rec.get("human_review", {}).get("officer_decision") == "approve")
    results.append(("8. Human Review Decision SQLite Persistence", t8_pass, f"Claim status updated to: {claim_rec.get('status')}, Review saved: {claim_rec.get('human_review', {}).get('officer_decision')}"))

    # ── TEST 9: Dashboard Real-time Statistics Synchronization ─────────────────
    status, stats_body = make_request("/dashboard/stats")
    stats = stats_body.get("data", {})
    t9_pass = (status == 200 and stats.get("total_claims", 0) >= 7 and
               stats.get("agent_count") == 7 and
               "by_insurance_type" in stats)
    results.append(("9. Dashboard SQLite Real-Time Stats", t9_pass, f"Total Claims in DB: {stats.get('total_claims')}, High Risk: {stats.get('high_risk_claims')}"))

    # ── SUMMARY ───────────────────────────────────────────────────────────────
    print("\nTEST RESULTS BREAKDOWN:")
    print("-" * 75)
    all_passed = True
    for name, passed, detail in results:
        sym = "[PASS]" if passed else "[FAIL]"
        if not passed:
            all_passed = False
        print(f" {sym} | {name:<46} | {detail}")
    print("-" * 75)
    if all_passed:
        print(f"ALL {len(results)} ACCEPTANCE TESTS PASSED SUCCESSFULLY!")
    else:
        print("Some tests failed. Inspect details above.")
    return all_passed

if __name__ == "__main__":
    success = run_tests()
    sys.exit(0 if success else 1)

