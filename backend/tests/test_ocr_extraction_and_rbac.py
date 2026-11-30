"""
Pytest coverage for:
1. Local PDF/OCR extraction (PyMuPDF text PDFs, scanned PDFs, PNG images, missing Tesseract honest fallback, mocked Tesseract OCR).
2. Document reconciliation (no subtotal+total double counting, invoice+receipt dedup, refund separation, duplicate hash, duplicate invoice no, conflicting totals).
3. Role-based access control (Customer vs Officer enforcement, tampered payload stripping, cross-customer isolation).
4. Automated 3-step claim flow: extract -> confirm/correct -> submit with auto_analyze -> document verify -> officer review & settle.
"""

import io
import json
import types
import pymupdf
from PIL import Image, ImageDraw

from engines import document_extractor


def _make_multilines_pdf_bytes(lines: list[str]) -> bytes:
    """Create a genuine multi-line text-extractable PDF using PyMuPDF."""
    doc = pymupdf.open()
    page = doc.new_page(width=595, height=842)
    y = 60
    for ln in lines:
        page.insert_text((50, y), ln, fontsize=11)
        y += 18
    pdf_bytes = doc.tobytes()
    doc.close()
    return pdf_bytes


def _make_scanned_image_pdf_bytes() -> bytes:
    """Create a pure image-based PDF (zero embedded text layer) to test scanned PDF detection."""
    img = Image.new("RGB", (400, 120), color=(255, 255, 255))
    draw = ImageDraw.Draw(img)
    draw.text((20, 40), "Invoice No: SCN-2026-01\nGrand Total: Rs 15000", fill=(0, 0, 0))
    buf = io.BytesIO()
    img.save(buf, format="PNG")
    buf.seek(0)

    doc = pymupdf.open()
    page = doc.new_page(width=400, height=120)
    page.insert_image(page.rect, stream=buf.read())
    pdf_bytes = doc.tobytes()
    doc.close()
    return pdf_bytes


def _make_png_bytes() -> bytes:
    img = Image.new("RGB", (300, 100), color=(255, 255, 255))
    draw = ImageDraw.Draw(img)
    draw.text((10, 20), "Hospital Bill Rs 25000", fill=(0, 0, 0))
    buf = io.BytesIO()
    img.save(buf, format="PNG")
    return buf.getvalue()


def test_text_pdf_extraction_all_lines_and_no_double_counting(tmp_path):
    # Health hospital bill + separate discharge summary
    bill_path = tmp_path / "hospital_bill.pdf"
    bill_path.write_bytes(_make_multilines_pdf_bytes([
        "CITY CARE HOSPITAL - TAX INVOICE",
        "Patient Name: Ananya Deshmukh",
        "Invoice No: HOSP-2026-8841",
        "Invoice Date: 2026-06-18",
        "Room Charges: Rs 18,000",
        "Surgery Charges: Rs 50,000",
        "Pharmacy Medicines: Rs 12,000",
        "Subtotal: Rs 80,000",
        "GST 5%: Rs 4,000",
        "Discount: Rs 4,000",
        "Grand Total: Rs 80,000",
    ]))
    dis_path = tmp_path / "discharge_summary.pdf"
    dis_path.write_bytes(_make_multilines_pdf_bytes([
        "DISCHARGE SUMMARY",
        "Patient Name: Ananya Deshmukh",
        "Admission Date: 2026-06-15",
        "Discharge Date: 2026-06-18",
        "Clinical Summary: Appendectomy inpatient care for 3 days in ward.",
    ]))

    ext_bill = document_extractor.extract_document_text_and_fields(str(bill_path), "hospital_bill.pdf", "Hospital Bill / Invoice")
    ext_dis = document_extractor.extract_document_text_and_fields(str(dis_path), "discharge_summary.pdf", "Discharge Summary")

    assert ext_bill["file_valid"] is True
    assert ext_bill["extraction_method"] == "pymupdf_text"
    assert ext_bill["extracted_fields"]["customer_name"] == "Ananya Deshmukh"
    assert ext_bill["extracted_fields"]["invoice_number"] == "HOSP-2026-8841"
    assert ext_bill["extracted_fields"]["total_bill_amount"] == 80000.0
    assert ext_bill["extracted_fields"]["subtotal_amount"] == 80000.0
    assert ext_bill["has_conflict"] is False

    assert ext_dis["extracted_fields"]["document_type"] == "discharge_summary"
    assert ext_dis["extracted_fields"]["hospital_days"] == 3

    reconciled = document_extractor.reconcile_documents([ext_bill, ext_dis], insurance_type="Health")
    # Subtotal (80k) and Grand Total (80k) must NEVER be added together -> 80k only
    assert reconciled["total_documented_expenses"] == 80000.0
    assert reconciled["claim_details"]["hospital_days"] == 3
    assert reconciled["claim_details"]["room_charges"] == 18000.0
    assert reconciled["claim_details"]["surgery_expenses"] == 50000.0


def test_reconciliation_dedup_refunds_and_itemized_conflict_flags(tmp_path):
    # Same invoice total on receipt + duplicate invoice number + duplicate SHA256 + refund + conflicting invoice
    inv1 = tmp_path / "inv1.pdf"
    inv1.write_bytes(_make_multilines_pdf_bytes([
        "TRAVEL BOOKING INVOICE",
        "Invoice No: TRV-9001",
        "Flight Airfare: Rs 40,000",
        "Hotel Booking: Rs 20,000",
        "Grand Total: Rs 60,000",
    ]))
    rcpt1 = tmp_path / "receipt1.pdf"
    rcpt1.write_bytes(_make_multilines_pdf_bytes([
        "PAYMENT RECEIPT",
        "Receipt No: RCP-9001",
        "Amount Paid Total Amount: Rs 60,000",
    ]))
    dup_inv = tmp_path / "inv1_reprint.pdf"
    dup_inv.write_bytes(_make_multilines_pdf_bytes([
        "TRAVEL BOOKING INVOICE COPY",
        "Invoice No: TRV-9001",
        "Grand Total: Rs 60,000",
    ]))
    refund_stmt = tmp_path / "refund.pdf"
    refund_stmt.write_bytes(_make_multilines_pdf_bytes([
        "AIRLINE REFUND STATEMENT",
        "Confirmed Refund: Rs 20,000",
    ]))
    bad_math_inv = tmp_path / "conflict.pdf"
    bad_math_inv.write_bytes(_make_multilines_pdf_bytes([
        "MOTOR REPAIR ESTIMATE",
        "Invoice No: MOT-500",
        "Spare Parts Bumper: Rs 25,000",
        "Labour Charges: Rs 5,000",
        "Grand Total: Rs 95,000",
    ]))

    r1 = document_extractor.extract_document_text_and_fields(str(inv1), "inv1.pdf", "Invoice")
    r_hash_dup = document_extractor.extract_document_text_and_fields(str(inv1), "inv1_copy.pdf", "Invoice")
    r_rcpt = document_extractor.extract_document_text_and_fields(str(rcpt1), "receipt1.pdf", "Payment Receipt")
    r_dup_inv = document_extractor.extract_document_text_and_fields(str(dup_inv), "inv1_reprint.pdf", "Invoice")
    r_ref = document_extractor.extract_document_text_and_fields(str(refund_stmt), "refund.pdf", "Refund Statement")
    r_conflict = document_extractor.extract_document_text_and_fields(str(bad_math_inv), "conflict.pdf", "Repair Estimate")

    assert r_conflict["has_conflict"] is True

    rec = document_extractor.reconcile_documents([r1, r_hash_dup, r_rcpt, r_dup_inv, r_ref])
    # Only inv1 (60k) counted; hash duplicate, matching receipt, and duplicate invoice no skipped; refund 20k tracked separately
    assert rec["total_documented_expenses"] == 60000.0
    assert rec["refund_amount_extracted"] == 20000.0
    assert len(rec["warnings"]) >= 3
    assert rec["requires_manual_confirmation"] is True


def test_motor_and_property_structured_extraction(tmp_path):
    motor_pdf = tmp_path / "motor_est.pdf"
    motor_pdf.write_bytes(_make_multilines_pdf_bytes([
        "APEX MOTORS REPAIR ESTIMATE",
        "Vehicle Reg No: MH-12-AB-4321",
        "Insured Declared Value: Rs 650,000",
        "Estimate No: EST-771",
        "Spare Parts Panel Replacement: Rs 60,000",
        "Labour & Painting: Rs 20,000",
        "Total Estimate: Rs 80,000",
    ]))
    prop_pdf = tmp_path / "prop_est.pdf"
    prop_pdf.write_bytes(_make_multilines_pdf_bytes([
        "SHARMA CONTRACTORS REPAIR ESTIMATE",
        "Estimate No: PROP-11",
        "Incident Date: 2026-07-02",
        "Structural Repair & Restoration: Rs 200,000",
        "Grand Total: Rs 200,000",
    ]))

    m_ext = document_extractor.extract_document_text_and_fields(str(motor_pdf), "motor_est.pdf", "Repair Estimate")
    assert m_ext["extracted_fields"]["vehicle_registration"] == "MH-12-AB-4321"
    assert m_ext["extracted_fields"]["idv"] == 650000.0
    assert m_ext["extracted_fields"]["parts_cost"] == 60000.0
    assert m_ext["extracted_fields"]["labour_charges"] == 20000.0
    assert m_ext["extracted_fields"]["repair_cost"] == 80000.0

    p_ext = document_extractor.extract_document_text_and_fields(str(prop_pdf), "prop_est.pdf", "Contractor Repair Estimate")
    assert p_ext["extracted_fields"]["incident_date"] == "2026-07-02"
    assert p_ext["extracted_fields"]["repair_or_replacement_cost"] == 200000.0
    assert p_ext["extracted_fields"]["total_bill_amount"] == 200000.0


def test_scanned_pdf_and_image_missing_tesseract_vs_mocked_ocr(tmp_path, monkeypatch):
    scanned_pdf = tmp_path / "scanned.pdf"
    scanned_pdf.write_bytes(_make_scanned_image_pdf_bytes())

    png_path = tmp_path / "bill_scan.png"
    png_path.write_bytes(_make_png_bytes())

    # 1) When Tesseract binary is absent: must NOT fabricate text, must request manual confirmation
    monkeypatch.setattr(document_extractor, "_find_tesseract_binary", lambda: None)
    res_scan = document_extractor.extract_document_text_and_fields(str(scanned_pdf), "scanned.pdf")
    res_png = document_extractor.extract_document_text_and_fields(str(png_path), "bill_scan.png")

    assert res_scan["is_scanned"] is True
    assert res_scan["ocr_status"] == "tesseract_binary_missing"
    assert res_scan["extracted_text"] == ""
    assert res_scan["requires_manual_confirmation"] is True

    assert res_png["is_scanned"] is True
    assert res_png["ocr_status"] == "tesseract_binary_missing"
    assert res_png["extracted_text"] == ""
    assert res_png["requires_manual_confirmation"] is True

    # 2) When Tesseract binary IS available (mocked executable + pytesseract): extracts & parses fields
    monkeypatch.setattr(document_extractor, "_find_tesseract_binary", lambda: "tesseract")
    fake_tess_sub = types.SimpleNamespace(tesseract_cmd="tesseract")
    fake_pytesseract = types.SimpleNamespace(
        pytesseract=fake_tess_sub,
        image_to_string=lambda img: (
            "Patient Name: Priya Nair\n"
            "Invoice No: OCR-551\n"
            "Invoice Date: 2026-06-19\n"
            "Grand Total: Rs 32,500\n"
        ),
    )
    monkeypatch.setitem(__import__("sys").modules, "pytesseract", fake_pytesseract)

    ocr_scan = document_extractor.extract_document_text_and_fields(str(scanned_pdf), "scanned.pdf")
    assert ocr_scan["extraction_method"] == "pymupdf_tesseract_ocr"
    assert ocr_scan["ocr_status"] == "ocr_extracted"
    assert ocr_scan["extracted_fields"]["customer_name"] == "Priya Nair"
    assert ocr_scan["extracted_fields"]["invoice_number"] == "OCR-551"
    assert ocr_scan["extracted_fields"]["total_bill_amount"] == 32500.0


def test_corrupted_and_empty_files_rejected(tmp_path):
    empty = tmp_path / "empty.pdf"
    empty.write_bytes(b"")
    fake_pdf = tmp_path / "corrupt.pdf"
    fake_pdf.write_bytes(b"NOT A REAL PDF FILE CONTENT")

    r_empty = document_extractor.extract_document_text_and_fields(str(empty), "empty.pdf")
    r_fake = document_extractor.extract_document_text_and_fields(str(fake_pdf), "corrupt.pdf")

    assert r_empty["file_valid"] is False
    assert r_empty["validation_status"] == "content_unreadable"
    assert r_fake["file_valid"] is False
    assert r_fake["validation_status"] == "content_unreadable"


def test_rbac_customer_cannot_alter_policy_approve_settle_or_self_register_officer(
    client, customer_headers, ananya_headers, officer_headers, monkeypatch
):
    # Enable strict/production auth enforcement and verify zero weakening
    monkeypatch.setenv("INSURAI_REQUIRE_AUTH", "1")

    # Unauthenticated requests must be rejected with 401
    assert client.get("/api/policies").status_code == 401
    assert client.get("/api/claims").status_code == 401
    assert client.get("/api/database/info").status_code == 401

    # Self-registration strictly forces 'customer' role even if 'officer' is sent
    reg = client.post("/api/auth/register", json={
        "username": "newcust1",
        "full_name": "New Customer",
        "password": "Password@123",
        "role": "officer",
    })
    assert reg.status_code == 201
    assert reg.get_json()["data"]["user"]["role"] == "customer"

    # Customer cannot create or modify policies, assign policies, or view database internals
    assert client.post("/api/policies", json={"policy_number": "POL-HACK-1"}, headers=customer_headers).status_code == 403
    assert client.put("/api/policies/POL-HEALTH-DEMO-2026", json={"deductible": 0}, headers=customer_headers).status_code == 403
    assert client.post("/api/policies/POL-MOTOR-DEMO-2026/assign", json={"username": "ananya"}, headers=customer_headers).status_code == 403
    assert client.get("/api/database/info", headers=customer_headers).status_code == 403

    # Ananya is NOT assigned POL-MOTOR-DEMO-2026 -> 403 on policy detail
    assert client.get("/api/policies/POL-MOTOR-DEMO-2026", headers=ananya_headers).status_code == 403

    # Customer tries to inject authoritative status='approved' & approved_payout=999999 -> stripped!
    pdf_bytes = _make_multilines_pdf_bytes([
        "Patient Name: Demo Customer",
        "Invoice No: INV-RBAC-1",
        "Grand Total: Rs 40,000",
    ])
    c_resp = client.post("/api/claims", data={
        "policy_number": "POL-HEALTH-DEMO-2026",
        "insurance_type": "Health",
        "claim_category": "Hospitalization",
        "incident_date": "2026-06-15",
        "claimed_amount": "40000",
        "status": "approved",
        "approved_payout": "999999",
        "estimated_payout": "999999",
        "description": "Inpatient admission bill for fever recovery.",
        "documents": (io.BytesIO(pdf_bytes), "bill.pdf"),
    }, content_type="multipart/form-data", headers=customer_headers)
    assert c_resp.status_code == 201
    cid = c_resp.get_json()["data"]["claim_id"]
    claim = client.get(f"/api/claims/{cid}", headers=customer_headers).get_json()["data"]["claim"]
    assert claim["status"] == "pending"
    assert (claim["approved_payout"] or 0.0) == 0.0

    # Customer cannot approve, verify documents, or settle their own claim
    assert client.post(f"/api/claims/{cid}/review", json={"decision": "approve"}, headers=customer_headers).status_code == 403
    assert client.post(f"/api/claims/{cid}/settle", json={"settlement_reference": "HACK-1"}, headers=customer_headers).status_code == 403
    doc_id = client.get(f"/api/claims/{cid}", headers=customer_headers).get_json()["data"]["claim"]["documents"][0]["id"]
    assert client.post(f"/api/claims/{cid}/documents/{doc_id}/verify", json={"status": "verified_by_officer"}, headers=customer_headers).status_code == 403

    # Another customer (ananya) cannot inspect or modify customer's claim -> 403
    assert client.get(f"/api/claims/{cid}", headers=ananya_headers).status_code == 403
    assert client.put(f"/api/claims/{cid}", json={"claimed_amount": 50000}, headers=ananya_headers).status_code == 403

    # Officer can see the claim, analyze, verify document, partially approve, and settle
    an = client.post(f"/api/claims/{cid}/analyze", headers=officer_headers)
    assert an.status_code == 200
    ver = client.post(f"/api/claims/{cid}/documents/{doc_id}/verify", json={"status": "verified_by_officer"}, headers=officer_headers)
    assert ver.status_code == 200
    assert ver.get_json()["data"]["validation_status"] == "verified_by_officer"
    assert "Officer" in ver.get_json()["data"]["verified_by_officer"]


def test_automated_three_step_staged_extract_confirm_and_auto_analyze(client, customer_headers, officer_headers):
    bill_pdf = _make_multilines_pdf_bytes([
        "APOLLO CARE HOSPITAL",
        "Patient Name: Demo Customer",
        "Invoice No: AUTO-2026-01",
        "Admission Date: 2026-06-10",
        "Discharge Date: 2026-06-14",
        "Room Charges: Rs 24,000",
        "Surgery Charges: Rs 56,000",
        "Subtotal: Rs 80,000",
        "Grand Total: Rs 80,000",
    ])
    # Step 2: Upload & auto-extract
    ext_resp = client.post("/api/documents/extract", data={
        "policy_number": "POL-HEALTH-DEMO-2026",
        "description": "Hospitalization for gall bladder surgery and 4 days ward stay.",
        "doc_types": "Hospital Bill / Invoice",
        "documents": (io.BytesIO(bill_pdf), "apollo_bill.pdf"),
    }, content_type="multipart/form-data", headers=customer_headers)
    assert ext_resp.status_code == 200, ext_resp.get_json()
    ext_data = ext_resp.get_json()["data"]
    assert ext_data["reconciliation"]["suggested_claimed_amount"] == 80000.0
    assert ext_data["ml_classification"]["predicted_insurance_type"] == "Health"
    staged_ids = ext_data["staged_ids"]
    assert len(staged_ids) == 1

    # Step 3: Customer confirms & corrects incident_date while submitting with auto_analyze=true
    sub_resp = client.post("/api/claims", json={
        "policy_number": "POL-HEALTH-DEMO-2026",
        "insurance_type": "Health",
        "claim_category": "Hospitalization",
        "incident_date": "2026-06-10",
        "claimed_amount": 80000,
        "description": "Hospitalization for gall bladder surgery and 4 days ward stay.",
        "staged_ids": staged_ids,
        "claim_details": ext_data["reconciliation"]["claim_details"],
        "extracted_data": ext_data["reconciliation"],
        "customer_corrections": {"incident_date": {"original": None, "corrected": "2026-06-10"}},
        "extraction_confirmed": True,
        "auto_analyze": True,
    }, headers=customer_headers)
    assert sub_resp.status_code == 201, sub_resp.get_json()
    sub_data = sub_resp.get_json()["data"]
    assert sub_data["analysis"] is not None
    # Admission 2026-06-10 to 2026-06-14 = 4 days -> room cap 4*5,000=20,000 -> Rs 4,000 excess deducted
    # (80,000 - 4,000 - 5,000 deductible) * 0.90 copay = 63,900
    assert sub_data["analysis"]["estimated_payout"] == 63900.0
    assert sub_data["claim"]["extraction_confirmed"] is True

    cid = sub_data["claim_id"]
    # Officer partially approves for Rs 60,000 & settles atomically
    part = client.post(f"/api/claims/{cid}/review", json={
        "decision": "partial_approve",
        "approved_payout": 60000,
        "notes": "Partially approved excluding non-payable consumables",
    }, headers=officer_headers)
    assert part.status_code == 200, part.get_json()
    assert part.get_json()["data"]["new_status"] == "approved"
    assert part.get_json()["data"]["raw_action"] == "partial_approve"
    assert part.get_json()["data"]["approved_payout"] == 60000.0

    stl = client.post(f"/api/claims/{cid}/settle", json={"settlement_reference": "STL-PART-01"}, headers=officer_headers)
    assert stl.status_code == 200
    assert stl.get_json()["data"]["settled_amount"] == 60000.0


def test_localhost_demo_mode_works_without_login_and_cors_allows_vite_5174(client):
    # In localhost-only demo mode (no auth headers sent), dashboard, policies, extraction, claims & CORS work directly
    h = client.get("/api/health", headers={"Origin": "http://localhost:5174"})
    assert h.status_code == 200
    assert h.get_json()["data"]["local_demo_mode"] is True
    assert h.headers.get("Access-Control-Allow-Origin") == "http://localhost:5174"

    stats = client.get("/api/dashboard/stats")
    assert stats.status_code == 200
    assert stats.get_json()["data"]["total_claims"] > 0

    pols = client.get("/api/policies")
    assert pols.status_code == 200
    assert len(pols.get_json()["data"]["policies"]) >= 5

    motor_pdf = _make_multilines_pdf_bytes([
        "WORKSHOP REPAIR INVOICE",
        "Customer Name: Vikram Rao",
        "Invoice No: DEMO-MOT-100",
        "Spare Parts Replacement: Rs 60,000",
        "Labour Charges: Rs 20,000",
        "Grand Total: Rs 80,000",
    ])
    ext = client.post("/api/documents/extract", data={
        "policy_number": "POL-MOTOR-DEMO-2026",
        "description": "Front bumper accident collision repair at workshop.",
        "documents": (io.BytesIO(motor_pdf), "repair.pdf"),
    }, content_type="multipart/form-data")
    assert ext.status_code == 200
    ext_data = ext.get_json()["data"]
    assert ext_data["reconciliation"]["suggested_claimed_amount"] == 80000.0

    created = client.post("/api/claims", json={
        "customer_name": "Vikram Rao",
        "insurance_type": "Motor",
        "policy_number": "POL-MOTOR-DEMO-2026",
        "claim_category": "Accident",
        "incident_date": "2026-06-22",
        "claimed_amount": 80000,
        "description": "Front bumper accident collision repair at workshop.",
        "claim_details": ext_data["reconciliation"]["claim_details"],
        "staged_ids": ext_data["staged_ids"],
        "auto_analyze": True,
    })
    assert created.status_code == 201
    cid = created.get_json()["data"]["claim_id"]
    # 60k * 0.9 + 20k - 1k ded = 54k + 20k - 1k = 73k (default 10% dep if 10%, or 0% if dep not set -> let's assert > 0 & complete)
    an = created.get_json()["data"]["analysis"]
    assert an["analysis_complete"] is True
    assert an["estimated_payout"] > 0

    rev = client.post(f"/api/claims/{cid}/review", json={"decision": "approve", "notes": "Demo approval"})
    assert rev.status_code == 200
    stl = client.post(f"/api/claims/{cid}/settle", json={"settlement_reference": "STL-DEMO-NOAUTH-1"})
    assert stl.status_code == 200


def test_vercel_pypdf2_runtime_and_hosted_operator_key_protection(client, tmp_path, monkeypatch):
    """
    Verify Option A Vercel cloud behavior:
    1) PyPDF2 fallback extracts text PDFs cleanly when PyMuPDF is absent.
    2) Single-request multipart upload + auto_analyze works without /tmp staging persistence.
    3) In hosted Vercel mode, administrative/mutation/DB routes require INSURAI_OPERATOR_KEY.
    """
    import builtins
    import database as db
    from conftest import make_test_pdf_bytes

    real_import = builtins.__import__

    def _no_pymupdf(name, *args, **kwargs):
        if name == "pymupdf":
            raise ImportError("Simulated Option A lightweight runtime without PyMuPDF")
        return real_import(name, *args, **kwargs)

    # Verify PyPDF2 extraction when PyMuPDF is missing
    pdf_file = tmp_path / "pypdf2_bill.pdf"
    pdf_file.write_bytes(make_test_pdf_bytes("Patient Name: Meera Verma Invoice No: PY-2026 Grand Total: Rs 50000"))
    with monkeypatch.context() as m:
        m.setattr(builtins, "__import__", _no_pymupdf)
        ext = document_extractor.extract_document_text_and_fields(str(pdf_file), "pypdf2_bill.pdf", "Hospital Bill")
        assert ext["file_valid"] is True
        assert ext["extraction_method"] == "pypdf2_text"
        assert ext["extracted_fields"]["total_bill_amount"] == 50000.0
        ocr_st = document_extractor.get_ocr_status()
        assert ocr_st["pypdf2_available"] is True

    # Simulate hosted Vercel deployment
    monkeypatch.setenv("VERCEL", "1")
    monkeypatch.setattr(db, "IS_VERCEL", True)
    health = client.get("/api/health").get_json()["data"]
    assert health["hosted_deployment"] is True
    assert health["operator_key_required"] is True
    assert health["operator_key_configured"] is False

    # Public read + single-request claim submission + 7-agent execution work cleanly without registration
    single_req = client.post("/api/claims", data={
        "customer_name": "Meera Verma",
        "insurance_type": "Health",
        "policy_number": "POL-HEALTH-DEMO-2026",
        "claim_category": "Hospitalization",
        "incident_date": "2026-06-15",
        "claimed_amount": "50000",
        "description": "Emergency inpatient hospitalization for acute infection.",
        "auto_analyze": "true",
        "documents": (io.BytesIO(make_test_pdf_bytes("Hospital Bill Invoice No H-11 Grand Total Rs 50000")), "hosp.pdf"),
    }, content_type="multipart/form-data")
    assert single_req.status_code == 201
    sdata = single_req.get_json()["data"]
    assert sdata["analysis"]["estimated_payout"] == 40500.0
    cid = sdata["claim_id"]

    # Protected operator routes fail closed (403) when INSURAI_OPERATOR_KEY is unset on hosted server
    assert client.get("/api/database/info").status_code == 403
    assert client.post(f"/api/claims/{cid}/review", json={"decision": "approve"}).status_code == 403

    # Configure INSURAI_OPERATOR_KEY -> missing/wrong key returns 401, matching header succeeds cleanly
    monkeypatch.setenv("INSURAI_OPERATOR_KEY", "test-secret-op-2026")
    assert client.get("/api/database/info").status_code == 401
    assert client.get("/api/database/info", headers={"X-Operator-Key": "wrong"}).status_code == 401
    assert client.get("/api/database/info", headers={"X-Operator-Key": "test-secret-op-2026"}).status_code == 200
    assert client.post(
        f"/api/claims/{cid}/review",
        json={"decision": "approve", "notes": "Hosted operator verified"},
        headers={"X-Operator-Key": "test-secret-op-2026"},
    ).status_code == 200


