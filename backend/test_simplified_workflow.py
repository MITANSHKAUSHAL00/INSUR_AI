"""
Automated Test Suite for InsurAI Simplified Workflow
Tests:
1. Health Insurance Claim - General Checklist, User Payout, Missing Docs Handling, Officer Review
2. Motor Insurance Claim - General Checklist, Deductible, User Payout
3. Travel Insurance Claim - General Checklist, Edit Payout & Re-analysis
4. Property Insurance Claim - General Checklist, Document Upload & Matched File, Officer Decision
"""

import sys
import io
import requests

if sys.platform.startswith('win'):
    try:
        sys.stdout.reconfigure(encoding='utf-8')
    except Exception:
        pass

BASE_URL = "http://127.0.0.1:5000/api"

def print_section(title):
    print("\n" + "=" * 70)
    print(f" {title}")
    print("=" * 70)

def test_health_claim():
    print_section("TEST 1: Health Insurance Claim")
    payload = {
        "customer_name": "Ramesh Sharma",
        "insurance_type": "Health",
        "claim_category": "Hospitalization",
        "incident_date": "2026-10-15",
        "claimed_amount": 85000.0,
        "estimated_payout": 75000.0,
        "deductible": 5000.0,
        "payout_notes": "Based on hospital quotation minus non-medical items",
        "description": "Emergency appendectomy at City Care Hospital"
    }
    
    resp = requests.post(f"{BASE_URL}/claims", json=payload)
    assert resp.status_code == 201, f"Failed to create claim: {resp.text}"
    data = resp.json()["data"]
    claim = data["claim"]
    claim_id = claim["id"]
    print(f"[OK] Health Claim Created. ID={claim_id}, Claim Number={claim['claim_number']}")
    assert claim["estimated_payout"] == 75000.0
    assert claim["deductible"] == 5000.0
    assert claim["payout_notes"] == "Based on hospital quotation minus non-medical items"
    print(f"[OK] User-Entered Estimated Payout verified: \u20b9{claim['estimated_payout']:,.2f}")

    # Run Analysis
    resp = requests.post(f"{BASE_URL}/claims/{claim_id}/analyze")
    assert resp.status_code == 200, f"Analysis failed: {resp.text}"
    analysis = resp.json()["data"]
    
    # Check Document Agent
    doc_res = analysis["agent_results"]["document"]
    print(f"[OK] Document Agent Status: {doc_res['status']}")
    raw_checklist = doc_res.get("checklist") or doc_res["output"].get("checklist", [])
    checklist = [c['name'] if isinstance(c, dict) else str(c) for c in raw_checklist]
    assert any("admission and discharge summary" in c.lower() for c in checklist), "Health checklist missing discharge summary"
    assert any("hospital bill" in c.lower() for c in checklist), "Health checklist missing hospital bill"
    assert any("doctor's prescription" in c.lower() for c in checklist), "Health checklist missing prescription"
    assert any("diagnostic and laboratory" in c.lower() for c in checklist), "Health checklist missing lab reports"
    print(f"[OK] Health General Checklist verified ({len(checklist)} items):")
    for item in checklist:
        print(f"     - {item}")
    
    # Verify missing docs do not trigger high fraud risk
    fraud_res = analysis["agent_results"]["anomaly"]
    risk_score = fraud_res["output"]["risk_score"]
    risk_level = fraud_res["output"]["risk_level"]
    print(f"[OK] Anomaly Agent Risk Score: {risk_score}/100 ({risk_level}). Not falsely flagged as high fraud.")
    assert risk_level != "HIGH", f"Missing documents should not cause high risk! Got {risk_level}"

    # Check Billing Agent
    billing_res = analysis["agent_results"]["billing"]
    assert billing_res["estimated_payout"] == 75000.0
    assert billing_res["deductible"] == 5000.0
    print(f"[OK] Billing Agent preserved user estimated payout: \u20b9{billing_res['estimated_payout']:,.2f}")

    # Check Assessment Agent
    assessment_res = analysis["agent_results"]["assessment"]
    print(f"[OK] Assessment Recommendation: {assessment_res.get('recommended_action') or assessment_res['output'].get('recommended_action')}")

    # Officer Review
    review_payload = {
        "decision": "request_more_info",
        "notes": "Please provide the official hospital discharge summary and pharmacy receipts.",
        "officer_name": "Claims Officer Mehra"
    }
    resp = requests.post(f"{BASE_URL}/claims/{claim_id}/review", json=review_payload)
    assert resp.status_code == 200, f"Review failed: {resp.text}"
    updated_claim = resp.json()["data"]["claim"]
    assert updated_claim["status"] == "pending_info"
    assert updated_claim["human_review"]["officer_decision"] == "request_more_info"
    print(f"[OK] Officer review recorded: status={updated_claim['status']}, officer_decision={updated_claim['human_review']['officer_decision']}")
    return claim_id

def test_motor_claim():
    print_section("TEST 2: Motor Insurance Claim")
    payload = {
        "customer_name": "Priya Verma",
        "insurance_type": "Motor",
        "claim_category": "Accidental Damage",
        "incident_date": "2026-10-10",
        "claimed_amount": 42000.0,
        "estimated_payout": 38000.0,
        "deductible": 2000.0,
        "payout_notes": "Surveyor initial inspection estimate less voluntary deductible",
        "description": "Rear bumper and tailgate collision on NH44"
    }
    
    resp = requests.post(f"{BASE_URL}/claims", json=payload)
    assert resp.status_code == 201, f"Failed to create motor claim: {resp.text}"
    claim = resp.json()["data"]["claim"]
    claim_id = claim["id"]
    print(f"[OK] Motor Claim Created. ID={claim_id}, Claim Number={claim['claim_number']}")

    # Analyze
    resp = requests.post(f"{BASE_URL}/claims/{claim_id}/analyze")
    assert resp.status_code == 200
    analysis = resp.json()["data"]
    
    # Verify Motor checklist
    doc_res = analysis["agent_results"]["document"]
    raw_checklist = doc_res.get("checklist") or doc_res["output"].get("checklist", [])
    checklist = [c['name'] if isinstance(c, dict) else str(c) for c in raw_checklist]
    assert any("registration certificate" in c.lower() for c in checklist)
    assert any("driving licence" in c.lower() for c in checklist)
    assert any("accident photographs" in c.lower() for c in checklist)
    assert any("repair estimate" in c.lower() for c in checklist)
    print(f"[OK] Motor General Checklist verified ({len(checklist)} items):")
    for item in checklist:
        print(f"     - {item}")
    
    billing_res = analysis["agent_results"]["billing"]
    assert billing_res["estimated_payout"] == 38000.0
    print(f"[OK] Motor Billing user payout: \u20b9{billing_res['estimated_payout']:,.2f}")
    return claim_id

def test_travel_claim_and_edit():
    print_section("TEST 3: Travel Insurance Claim & Manual Payout Edit")
    payload = {
        "customer_name": "Arjun Nair",
        "insurance_type": "Travel",
        "claim_category": "Flight Delay / Cancellation",
        "incident_date": "2026-10-05",
        "claimed_amount": 28000.0,
        "estimated_payout": 25000.0,
        "deductible": 0.0,
        "payout_notes": "Hotel and rebooking expense incurred during 18hr delay",
        "description": "International connecting flight cancelled in Frankfurt"
    }
    
    resp = requests.post(f"{BASE_URL}/claims", json=payload)
    assert resp.status_code == 201
    claim = resp.json()["data"]["claim"]
    claim_id = claim["id"]
    print(f"[OK] Travel Claim Created. ID={claim_id}")

    # Initial Analysis
    resp = requests.post(f"{BASE_URL}/claims/{claim_id}/analyze")
    assert resp.status_code == 200
    doc_res = resp.json()["data"]["agent_results"]["document"]
    raw_checklist = doc_res.get("checklist") or doc_res["output"].get("checklist", [])
    checklist = [c['name'] if isinstance(c, dict) else str(c) for c in raw_checklist]
    assert any("flight or travel booking confirmation" in c.lower() for c in checklist)
    assert any("cancellation or delay confirmation" in c.lower() for c in checklist)
    assert any("cancellation invoice and refund statement" in c.lower() for c in checklist)
    print(f"[OK] Travel General Checklist verified ({len(checklist)} items):")
    for item in checklist:
        print(f"     - {item}")

    # User Edits Payout Details
    edit_payload = {
        "customer_name": "Arjun Nair",
        "insurance_type": "Travel",
        "claim_category": "Flight Delay / Cancellation",
        "incident_date": "2026-10-05",
        "claimed_amount": 28000.0,
        "estimated_payout": 27000.0,  # Updated from 25000 to 27000
        "deductible": 500.0,          # Added 500 deductible
        "payout_notes": "Updated after receipt of hotel meal addendum (minus ₹500 airline voucher)",
        "description": "International connecting flight cancelled in Frankfurt with overnight layover"
    }
    resp = requests.put(f"{BASE_URL}/claims/{claim_id}", json=edit_payload)
    assert resp.status_code == 200, f"Failed to edit claim: {resp.text}"
    updated = resp.json()["data"]["claim"]
    assert updated["estimated_payout"] == 27000.0
    assert updated["deductible"] == 500.0
    print(f"[OK] Claim Edited successfully! New payout=\u20b9{updated['estimated_payout']:,.2f}, deductible=\u20b9{updated['deductible']:,.2f}")

    # Re-analyze claim
    resp = requests.post(f"{BASE_URL}/claims/{claim_id}/analyze")
    assert resp.status_code == 200
    re_analysis = resp.json()["data"]
    re_billing = re_analysis["agent_results"]["billing"]
    assert re_billing["estimated_payout"] == 27000.0, f"Expected 27000 but got {re_billing['estimated_payout']}"
    assert re_billing["deductible"] == 500.0
    print(f"[OK] Re-analysis reflects updated user payout: \u20b9{re_billing['estimated_payout']:,.2f}")
    return claim_id

def test_property_claim_and_document():
    print_section("TEST 4: Property Insurance Claim, Document Upload & Final Officer Approval")
    payload = {
        "customer_name": "Sunita Rao",
        "insurance_type": "Property",
        "claim_category": "Water Damage",
        "incident_date": "2026-10-18",
        "claimed_amount": 150000.0,
        "estimated_payout": 120000.0,
        "deductible": 10000.0,
        "payout_notes": "Civil contractor assessment for water seepage and wooden flooring replacement",
        "description": "Burst water pipe in main bathroom caused extensive floor seepage"
    }
    
    resp = requests.post(f"{BASE_URL}/claims", json=payload)
    assert resp.status_code == 201
    claim = resp.json()["data"]["claim"]
    claim_id = claim["id"]
    print(f"[OK] Property Claim Created. ID={claim_id}")

    # Verify Property checklist
    resp = requests.post(f"{BASE_URL}/claims/{claim_id}/analyze")
    assert resp.status_code == 200
    doc_res = resp.json()["data"]["agent_results"]["document"]
    raw_checklist = doc_res.get("checklist") or doc_res["output"].get("checklist", [])
    checklist = [c['name'] if isinstance(c, dict) else str(c) for c in raw_checklist]
    assert any("damage photographs" in c.lower() for c in checklist)
    assert any("repair estimate or contractor invoice" in c.lower() for c in checklist)
    print(f"[OK] Property General Checklist verified ({len(checklist)} items):")
    for item in checklist:
        print(f"     - {item}")

    # Upload a document: contractor_repair_estimate.pdf
    dummy_pdf_content = b"%PDF-1.4 Mock damage photos and contractor repair estimate"
    files = {
        "file": ("contractor_repair_estimate.pdf", io.BytesIO(dummy_pdf_content), "application/pdf")
    }
    resp = requests.post(f"{BASE_URL}/claims/{claim_id}/documents", files=files)
    assert resp.status_code == 201, f"Failed to upload document: {resp.text}"
    print(f"[OK] Document uploaded successfully: contractor_repair_estimate.pdf")

    # Re-analyze claim to verify Document Agent matches the uploaded document
    resp = requests.post(f"{BASE_URL}/claims/{claim_id}/analyze")
    assert resp.status_code == 200
    analysis = resp.json()["data"]
    doc_res = analysis["agent_results"]["document"]
    total_docs = doc_res["output"]["total_documents"]
    present = doc_res["output"]["present_documents"]
    print(f"[OK] Uploaded documents acknowledged: total={total_docs}")
    print(f"[OK] Matched checklist requirements: {present}")
    assert total_docs >= 1
    assert any("repair estimate" in m.lower() for m in present)

    # Officer Approval
    review_payload = {
        "decision": "approved",
        "notes": "Verified contractor estimate and property inspection report. Claim approved for user-entered payout.",
        "officer_name": "Senior Claims Officer Gupta"
    }
    resp = requests.post(f"{BASE_URL}/claims/{claim_id}/review", json=review_payload)
    assert resp.status_code == 200
    final_claim = resp.json()["data"]["claim"]
    assert final_claim["status"] == "approved"
    assert final_claim["human_review"]["officer_decision"] == "approve"
    print(f"[OK] Officer Final Decision Recorded: APPROVED (\u20b9{final_claim['estimated_payout']:,.2f})")
    return claim_id

def main():
    print("\nStarting InsurAI Simplified Workflow Test Suite...")
    try:
        test_health_claim()
        test_motor_claim()
        test_travel_claim_and_edit()
        test_property_claim_and_document()
        print("\n" + "=" * 70)
        print(" ALL 4 TESTS PASSED SUCCESSFULLY! ")
        print("=" * 70)
    except AssertionError as e:
        print(f"\n[FAIL] Test assertion failed: {e}")
        sys.exit(1)
    except Exception as e:
        print(f"\n[ERROR] Unexpected error: {e}")
        sys.exit(1)

if __name__ == "__main__":
    main()
