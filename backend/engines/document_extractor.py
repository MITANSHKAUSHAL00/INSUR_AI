"""
Local Document Reading, OCR & Invoice Reconciliation Engine for InsurAI.

Capabilities:
- Text-based PDF extraction via PyMuPDF (fitz) with PyPDF2 fallback
- Scanned PDF & Image OCR via Tesseract (pytesseract + Pillow) when Tesseract binary is present
- Clear detection and reporting when Tesseract binary is missing (never fabricates OCR output)
- Structured field extraction with verbatim evidence spans
- Invoice/receipt/estimate reconciliation that prevents double-counting subtotals,
  duplicate hashes, and duplicate invoice numbers
"""

import hashlib
import logging
import os
import re
import shutil
from datetime import datetime
from decimal import Decimal, ROUND_HALF_UP
from pathlib import Path

from engines.validation_engine import MONEY_QUANT

logger = logging.getLogger(__name__)

ALLOWED_EXTENSIONS = {'pdf', 'jpg', 'jpeg', 'png', 'gif', 'webp'}

COMMON_TESSERACT_PATHS = [
    r"C:\Program Files\Tesseract-OCR\tesseract.exe",
    r"C:\Program Files (x86)\Tesseract-OCR\tesseract.exe",
]


def _find_tesseract_binary() -> str | None:
    which_path = shutil.which('tesseract')
    if which_path:
        return which_path
    for cand in COMMON_TESSERACT_PATHS:
        if os.path.exists(cand):
            return cand
    return None


def get_ocr_status() -> dict:
    """Report genuine PDF parser and Tesseract OCR binary availability."""
    pymupdf_ok = False
    try:
        import pymupdf  # noqa: F401
        pymupdf_ok = True
    except ImportError:
        pass

    pypdf2_ok = False
    try:
        import PyPDF2  # noqa: F401
        pypdf2_ok = True
    except ImportError:
        pass

    pytesseract_ok = False
    try:
        import pytesseract  # noqa: F401
        pytesseract_ok = True
    except ImportError:
        pass

    tess_bin = _find_tesseract_binary()
    ocr_ready = bool(pytesseract_ok and tess_bin)
    pdf_engine = 'pymupdf' if pymupdf_ok else ('pypdf2' if pypdf2_ok else 'none')

    instructions = None
    if not tess_bin:
        instructions = (
            "Tesseract OCR executable not found on PATH or OS. "
            "Text-based PDFs continue to extract locally via "
            f"{'PyMuPDF' if pymupdf_ok else 'PyPDF2'} without Tesseract. "
            "Scanned PDFs/images require manual amount confirmation unless Tesseract OCR is installed."
        )

    return {
        'pymupdf_available': pymupdf_ok,
        'pypdf2_available': pypdf2_ok,
        'pdf_engine': pdf_engine,
        'pytesseract_installed': pytesseract_ok,
        'tesseract_binary_found': bool(tess_bin),
        'tesseract_path': tess_bin,
        'ocr_ready': ocr_ready,
        'fallback_mode': f'text-pdf-parser-only ({pdf_engine})' if not ocr_ready else f'text-pdf ({pdf_engine})+tesseract-ocr',
        'installation_instructions': instructions,
    }


def _sha256_file(file_path: str) -> str:
    h = hashlib.sha256()
    with open(file_path, 'rb') as f:
        for chunk in iter(lambda: f.read(65536), b''):
            h.update(chunk)
    return h.hexdigest()


def _run_tesseract_on_pil_image(img) -> tuple[bool, str, str]:
    """Run pytesseract on a PIL Image if Tesseract binary is available."""
    try:
        import pytesseract
        from PIL import ImageOps
    except ImportError:
        return False, 'ocr_library_missing', ''

    tess_bin = _find_tesseract_binary()
    if not tess_bin:
        return False, 'tesseract_binary_missing', ''

    try:
        pytesseract.pytesseract.tesseract_cmd = tess_bin
        gray = ImageOps.grayscale(img)
        if gray.width < 900:
            scale = 2
            gray = gray.resize((gray.width * scale, gray.height * scale))
        text = pytesseract.image_to_string(gray) or ''
        cleaned = _clean_text(text)
        if cleaned:
            return True, 'ocr_extracted', cleaned
        return True, 'ocr_no_text', ''
    except Exception as e:
        logger.warning(f"[OCR] Tesseract execution failed: {e}")
        return True, 'ocr_failed', ''


def _clean_text(text: str) -> str:
    lines = [re.sub(r'[ \t]+', ' ', ln).strip() for ln in (text or '').splitlines()]
    lines = [ln for ln in lines if ln]
    return "\n".join(lines)[:15000]


def extract_document_text_and_fields(file_path: str, original_filename: str = '', declared_doc_type: str = '') -> dict:
    """
    Validate file signature, extract text (PyMuPDF text first, then Tesseract OCR if scanned/image),
    and parse structured claim fields with verbatim evidence.
    Never fabricates text or fields when extraction fails.
    """
    fname = original_filename or os.path.basename(file_path)
    ext = fname.rsplit('.', 1)[-1].lower() if '.' in fname else ''

    if not file_path or not os.path.exists(file_path):
        return {
            'filename': fname,
            'file_valid': False,
            'validation_status': 'file_missing',
            'extraction_method': 'none',
            'ocr_attempted': False,
            'ocr_status': 'not_applicable',
            'extracted_text': '',
            'requires_manual_confirmation': True,
            'issues': ['Uploaded file does not exist on disk.'],
            'extracted_fields': {},
            'evidence': {},
        }

    file_size = os.path.getsize(file_path)
    if file_size == 0:
        return {
            'filename': fname,
            'file_valid': False,
            'validation_status': 'content_unreadable',
            'extraction_method': 'none',
            'ocr_attempted': False,
            'ocr_status': 'not_applicable',
            'extracted_text': '',
            'requires_manual_confirmation': True,
            'issues': ['Uploaded file is empty (0 bytes).'],
            'extracted_fields': {},
            'evidence': {},
        }

    file_hash = _sha256_file(file_path)
    with open(file_path, 'rb') as f:
        header = f.read(16)

    extracted_text = ''
    extraction_method = 'none'
    ocr_attempted = False
    ocr_status = 'not_applicable'
    is_scanned = False
    issues = []

    if ext == 'pdf' or header.startswith(b'%PDF-'):
        if not header.startswith(b'%PDF-'):
            return {
                'filename': fname,
                'file_hash': file_hash,
                'file_valid': False,
                'validation_status': 'content_unreadable',
                'extraction_method': 'none',
                'ocr_attempted': False,
                'ocr_status': 'not_applicable',
                'extracted_text': '',
                'requires_manual_confirmation': True,
                'issues': ['File has .pdf extension but invalid PDF binary signature.'],
                'extracted_fields': {},
                'evidence': {},
            }

        # Step 1: Try PyMuPDF text extraction, fallback to PyPDF2
        pdf_pages = 0
        try:
            import pymupdf as fitz
            doc = fitz.open(file_path)
            pdf_pages = len(doc)
            if pdf_pages == 0:
                issues.append('PDF contains 0 pages.')
            else:
                text_chunks = [doc[i].get_text('text') or '' for i in range(min(pdf_pages, 10))]
                extracted_text = _clean_text('\n'.join(text_chunks))
                if len(extracted_text) >= 20:
                    extraction_method = 'pymupdf_text'
                else:
                    # Scanned PDF detected — attempt OCR on rendered pages
                    is_scanned = True
                    ocr_texts = []
                    from PIL import Image
                    import io
                    for i in range(min(pdf_pages, 5)):
                        pix = doc[i].get_pixmap(dpi=200)
                        img = Image.open(io.BytesIO(pix.tobytes('png')))
                        att, st, o_txt = _run_tesseract_on_pil_image(img)
                        ocr_attempted = ocr_attempted or att
                        ocr_status = st
                        if o_txt:
                            ocr_texts.append(o_txt)
                    if ocr_texts:
                        extracted_text = _clean_text('\n'.join(ocr_texts))
                        extraction_method = 'pymupdf_tesseract_ocr'
            doc.close()
        except ImportError:
            try:
                import PyPDF2
                with open(file_path, 'rb') as pf:
                    reader = PyPDF2.PdfReader(pf)
                    pdf_pages = len(reader.pages)
                    extracted_text = _clean_text('\n'.join((p.extract_text() or '') for p in reader.pages[:10]))
                    if len(extracted_text) >= 20:
                        extraction_method = 'pypdf2_text'
                    else:
                        is_scanned = True
                        ocr_status = 'pymupdf_unavailable_for_scanned_pdf'
            except Exception as e:
                issues.append(f'Corrupted or unreadable PDF: {str(e)[:90]}')
        except Exception as e:
            issues.append(f'Corrupted or unreadable PDF: {str(e)[:90]}')

    elif ext in ('jpg', 'jpeg', 'png', 'gif', 'webp'):
        try:
            from PIL import Image
            with Image.open(file_path) as img:
                img.verify()
            with Image.open(file_path) as img2:
                img2.load()
                att, st, o_txt = _run_tesseract_on_pil_image(img2)
                ocr_attempted = att
                ocr_status = st
                is_scanned = True
                if o_txt:
                    extracted_text = o_txt
                    extraction_method = 'pillow_tesseract_ocr'
        except Exception as e:
            issues.append(f'Corrupted or unreadable image: {str(e)[:90]}')
    else:
        issues.append(f"Unsupported file type '.{ext}'.")

    if issues:
        return {
            'filename': fname,
            'file_hash': file_hash,
            'file_valid': False,
            'validation_status': 'content_unreadable',
            'extraction_method': extraction_method,
            'ocr_attempted': ocr_attempted,
            'ocr_status': ocr_status,
            'is_scanned': is_scanned,
            'extracted_text': '',
            'requires_manual_confirmation': True,
            'issues': issues,
            'extracted_fields': {},
            'evidence': {},
        }

    # Parse structured fields ONLY from actually extracted text (never fabricate)
    parsed = parse_structured_fields(extracted_text, filename=fname, declared_doc_type=declared_doc_type)

    if extracted_text:
        validation_status = 'content_recognized'
        requires_confirm = bool(is_scanned and ocr_status != 'ocr_extracted') or parsed.get('has_conflict', False)
    else:
        validation_status = 'pending_human_verification' if is_scanned else 'content_unreadable'
        requires_confirm = True
        if ocr_status == 'tesseract_binary_missing':
            issues.append('Scanned PDF/image detected, but Tesseract OCR binary is not installed; manual confirmation required.')
        elif is_scanned:
            issues.append('No readable text could be extracted by OCR; manual entry/verification required.')

    return {
        'filename': fname,
        'file_hash': file_hash,
        'file_valid': True,
        'validation_status': validation_status,
        'extraction_method': extraction_method,
        'ocr_attempted': ocr_attempted,
        'ocr_status': ocr_status,
        'is_scanned': is_scanned,
        'extracted_text': extracted_text,
        'requires_manual_confirmation': requires_confirm,
        'issues': issues,
        'extracted_fields': parsed['fields'],
        'evidence': parsed['evidence'],
        'itemized_expenses': parsed['itemized_expenses'],
        'has_conflict': parsed['has_conflict'],
        'conflict_notes': parsed['conflict_notes'],
    }


def _parse_money_str(raw: str) -> Decimal | None:
    if not raw:
        return None
    cleaned = re.sub(r'[,\s]', '', raw)
    try:
        val = Decimal(cleaned).quantize(MONEY_QUANT, rounding=ROUND_HALF_UP)
        if val >= Decimal('0.00'):
            return val
    except Exception:
        pass
    return None


def _normalize_date(raw: str) -> str | None:
    raw = (raw or '').strip()
    for fmt in ('%Y-%m-%d', '%d/%m/%Y', '%d-%m-%Y', '%d %b %Y', '%d %B %Y', '%m/%d/%Y'):
        try:
            return datetime.strptime(raw, fmt).date().isoformat()
        except ValueError:
            continue
    return None


def _detect_document_kind(text_lower: str, declared_doc_type: str, filename: str) -> str:
    combined = f"{text_lower}\n{declared_doc_type.lower()}\n{filename.lower()}"
    if any(k in combined for k in ('discharge summary', 'date of admission', 'date of discharge', 'clinical summary')):
        if 'grand total' not in text_lower and 'invoice no' not in text_lower and 'total bill' not in text_lower:
            return 'discharge_summary'
    if any(k in combined for k in ('refund statement', 'refund receipt', 'credit memo', 'airline refund')):
        return 'refund_statement'
    if any(k in combined for k in ('repair estimate', 'quotation', 'workshop estimate', 'contractor estimate')):
        return 'estimate'
    if any(k in combined for k in ('payment receipt', 'receipt no', 'amount paid')) and 'invoice' not in text_lower:
        return 'receipt'
    if any(k in combined for k in ('invoice', 'tax invoice', 'hospital bill', 'itemized bill', 'pharmacy bill', 'bill no')):
        return 'invoice'
    if any(k in combined for k in ('prescription', 'rx')):
        return 'prescription'
    if any(k in combined for k in ('diagnostic', 'lab report', 'pathology')):
        return 'diagnostic_report'
    if any(k in combined for k in ('fir', 'police report', 'fire brigade')):
        return 'incident_report'
    return 'supporting_document'


def parse_structured_fields(text: str, filename: str = '', declared_doc_type: str = '') -> dict:
    """
    Extract structured fields and itemized expenses from document text with verbatim line evidence.
    """
    fields = {}
    evidence = {}
    itemized = []
    conflict_notes = []

    if not text:
        return {
            'fields': {'document_type': _detect_document_kind('', declared_doc_type, filename)},
            'evidence': {},
            'itemized_expenses': [],
            'has_conflict': False,
            'conflict_notes': [],
        }

    lines = [ln.strip() for ln in text.splitlines() if ln.strip()]
    text_lower = text.lower()
    doc_kind = _detect_document_kind(text_lower, declared_doc_type, filename)
    fields['document_type'] = doc_kind

    def _record(key: str, val, line: str):
        if key not in fields and val is not None and val != '':
            fields[key] = val
            evidence[key] = line

    money_pat = r'(?:₹|Rs\.?|INR)?\s*([0-9]{1,3}(?:,[0-9]{2,3})*(?:\.[0-9]{1,2})?|[0-9]+(?:\.[0-9]{1,2})?)'
    date_pat = r'(\d{4}-\d{2}-\d{2}|\d{2}[/-]\d{2}[/-]\d{4}|\d{1,2}\s+[A-Za-z]{3,9}\s+\d{4})'

    for line in lines:
        ll = line.lower()

        # Customer / Patient Name
        m_name = re.search(r'(?:patient\s*name|customer\s*name|claimant|insured\s*(?:party|name)|name)\s*[:\-]\s*([A-Za-z][A-Za-z .\'-]{1,60})', line, re.I)
        if m_name:
            _record('customer_name', m_name.group(1).strip(), line)

        # Invoice / Bill / Receipt Number
        m_inv = re.search(r'(?:invoice|bill|receipt|estimate)\s*(?:no\.?|number|#)\s*[:\-]?\s*([A-Za-z0-9][A-Za-z0-9\-/]{2,30})', line, re.I)
        if m_inv:
            _record('invoice_number', m_inv.group(1).strip(), line)

        # Dates
        m_adm = re.search(rf'(?:admission\s*date|date\s*of\s*admission|admitted\s*on)\s*[:\-]?\s*{date_pat}', line, re.I)
        if m_adm:
            nd = _normalize_date(m_adm.group(1))
            if nd:
                _record('admission_date', nd, line)

        m_dis = re.search(rf'(?:discharge\s*date|date\s*of\s*discharge|discharged\s*on)\s*[:\-]?\s*{date_pat}', line, re.I)
        if m_dis:
            nd = _normalize_date(m_dis.group(1))
            if nd:
                _record('discharge_date', nd, line)

        m_inc = re.search(rf'(?:incident\s*date|date\s*of\s*(?:incident|accident|loss|cancellation))\s*[:\-]?\s*{date_pat}', line, re.I)
        if m_inc:
            nd = _normalize_date(m_inc.group(1))
            if nd:
                _record('incident_date', nd, line)

        m_idate = re.search(rf'(?:invoice\s*date|bill\s*date|receipt\s*date|date)\s*[:\-]\s*{date_pat}', line, re.I)
        if m_idate:
            nd = _normalize_date(m_idate.group(1))
            if nd:
                _record('invoice_date', nd, line)

        # Vehicle Reg / IDV
        m_reg = re.search(r'(?:vehicle\s*reg(?:istration)?(?:\s*no\.?)?|reg(?:istration)?\s*no\.?)\s*[:\-]\s*([A-Z]{2}[-\s]?\d{1,2}[-\s]?[A-Z]{1,3}[-\s]?\d{1,4})', line, re.I)
        if m_reg:
            _record('vehicle_registration', m_reg.group(1).strip().upper(), line)

        m_idv = re.search(rf'(?:insured\s*declared\s*value|\bidv\b)\s*[:\-]?\s*{money_pat}', line, re.I)
        if m_idv:
            val = _parse_money_str(m_idv.group(1))
            if val is not None:
                _record('idv', float(val), line)

        # Refund amount
        if any(k in ll for k in ('refund received', 'confirmed refund', 'carrier refund', 'airline refund', 'refund amount', 'refunded')):
            m_ref = re.search(money_pat + r'\s*$', line) or re.search(rf'[:\-]\s*{money_pat}', line)
            if m_ref:
                val = _parse_money_str(m_ref.group(1))
                if val is not None:
                    _record('refund_amount', float(val), line)
                    continue

        # Discount / Tax / Subtotal / Grand Total
        if re.search(r'\b(?:grand\s*total|total\s*bill\s*amount|total\s*invoice\s*amount|net\s*payable|total\s*payable|final\s*total|total\s*amount|total\s*estimate|total\s*repair\s*cost)\b', ll):
            m_tot = re.search(rf'{money_pat}\s*$', line) or re.search(rf'[:\-]\s*{money_pat}', line)
            if m_tot:
                val = _parse_money_str(m_tot.group(1))
                if val is not None:
                    # Keep the last/highest explicit grand total if multiple total lines appear
                    fields['total_bill_amount'] = float(val)
                    evidence['total_bill_amount'] = line
                    continue

        if re.search(r'\b(?:sub[\s\-]?total|subtotal)\b', ll):
            m_sub = re.search(rf'{money_pat}\s*$', line) or re.search(rf'[:\-]\s*{money_pat}', line)
            if m_sub:
                val = _parse_money_str(m_sub.group(1))
                if val is not None:
                    _record('subtotal_amount', float(val), line)
                    continue

        if re.search(r'\b(?:gst|cgst|sgst|igst|tax|vat)\b', ll) and not re.search(r'tax\s*invoice', ll):
            m_tax = re.search(rf'{money_pat}\s*$', line) or re.search(rf'[:\-]\s*{money_pat}', line)
            if m_tax:
                val = _parse_money_str(m_tax.group(1))
                if val is not None:
                    fields['tax_amount'] = round(float(fields.get('tax_amount', 0.0)) + float(val), 2)
                    evidence['tax_amount'] = line
                    continue

        if re.search(r'\bdiscount\b', ll):
            m_disc = re.search(rf'{money_pat}\s*$', line) or re.search(rf'[:\-]\s*{money_pat}', line)
            if m_disc:
                val = _parse_money_str(m_disc.group(1))
                if val is not None:
                    _record('discount_amount', float(val), line)
                    continue

        # Hospital days explicit mention
        m_days = re.search(r'(\d{1,3})\s*(?:days?|nights?)\b', ll)
        if m_days and any(k in ll for k in ('room', 'stay', 'hospital', 'ward', 'icu', 'admission')):
            _record('hospital_days', int(m_days.group(1)), line)

        # Itemized line items (label: amount at end of line)
        m_item = re.match(rf'^([A-Za-z][A-Za-z0-9 /\-\(\)&,\.]{{2,60}}?)\s*(?:\.{{2,}}|[:\-])\s*{money_pat}\s*$', line)
        if m_item:
            label = m_item.group(1).strip()
            amt = _parse_money_str(m_item.group(2))
            if amt is not None and amt > Decimal('0.00'):
                l_lbl = label.lower()
                # Do not treat metadata or totals as itemized line items
                if any(skip in l_lbl for skip in ('invoice no', 'bill no', 'phone', 'gstin', 'idv', 'policy', 'subtotal', 'sub-total', 'grand total', 'total')):
                    continue
                hint = _classify_item_hint(l_lbl)
                itemized.append({'label': label, 'hint': hint, 'amount': float(amt), 'evidence': line})
                if hint and hint not in ('other',):
                    fields[hint] = round(float(fields.get(hint, 0.0)) + float(amt), 2)
                    evidence[hint] = line

    # Derive hospital_days from admission_date & discharge_date if not already set
    if 'hospital_days' not in fields and 'admission_date' in fields and 'discharge_date' in fields:
        try:
            d1 = datetime.strptime(fields['admission_date'], '%Y-%m-%d').date()
            d2 = datetime.strptime(fields['discharge_date'], '%Y-%m-%d').date()
            if d2 >= d1:
                days = max(1, (d2 - d1).days)
                fields['hospital_days'] = days
                evidence['hospital_days'] = f"Derived from {fields['admission_date']} to {fields['discharge_date']}"
        except Exception:
            pass

    # If repair_cost not explicitly tagged, derive from motor parts+labour or total_bill_amount on estimate
    if 'parts_cost' in fields or 'labour_charges' in fields:
        fields['repair_cost'] = round(float(fields.get('parts_cost', 0.0)) + float(fields.get('labour_charges', 0.0)), 2)
    elif doc_kind == 'estimate' and 'total_bill_amount' in fields:
        fields['repair_cost'] = fields['total_bill_amount']

    # Reconcile itemized sum vs grand total within this document
    has_conflict = False
    if itemized and 'total_bill_amount' in fields:
        items_sum = Decimal(str(sum(i['amount'] for i in itemized)))
        tax = Decimal(str(fields.get('tax_amount', 0.0)))
        disc = Decimal(str(fields.get('discount_amount', 0.0)))
        reconciled = (items_sum + tax - disc).quantize(MONEY_QUANT, rounding=ROUND_HALF_UP)
        declared_total = Decimal(str(fields['total_bill_amount'])).quantize(MONEY_QUANT, rounding=ROUND_HALF_UP)
        diff = abs(reconciled - declared_total)
        # Check if subtotal matches items_sum even if tax/disc wasn't captured, or if mismatch > ₹5
        if diff > Decimal('5.00'):
            # Also check items_sum directly in case tax was already inside items
            if abs(items_sum - declared_total) > Decimal('5.00'):
                has_conflict = True
                conflict_notes.append(
                    f"Itemized lines (₹{float(items_sum):,.2f}"
                    + (f" + tax ₹{float(tax):,.2f}" if tax else "")
                    + (f" - discount ₹{float(disc):,.2f}" if disc else "")
                    + f" = ₹{float(reconciled):,.2f}) differ from stated total ₹{float(declared_total):,.2f}."
                )
    elif not 'total_bill_amount' in fields and itemized:
        # Derive total from itemized + tax - discount when no grand total line existed
        items_sum = Decimal(str(sum(i['amount'] for i in itemized)))
        tax = Decimal(str(fields.get('tax_amount', 0.0)))
        disc = Decimal(str(fields.get('discount_amount', 0.0)))
        fields['total_bill_amount'] = float((items_sum + tax - disc).quantize(MONEY_QUANT, rounding=ROUND_HALF_UP))
        evidence['total_bill_amount'] = f"Sum of {len(itemized)} itemized line(s)"

    return {
        'fields': fields,
        'evidence': evidence,
        'itemized_expenses': itemized,
        'has_conflict': has_conflict,
        'conflict_notes': conflict_notes,
    }


def _classify_item_hint(label_lower: str) -> str:
    if any(k in label_lower for k in ('room rent', 'room charge', 'bed charge', 'ward charge')):
        return 'room_charges'
    if 'icu' in label_lower or 'intensive care' in label_lower:
        return 'icu_expenses'
    if any(k in label_lower for k in ('surgery', 'surgeon', 'operation', 'ot charge', 'anesthesia')):
        return 'surgery_expenses'
    if any(k in label_lower for k in ('doctor', 'consultation', 'physician')):
        return 'doctor_charges'
    if any(k in label_lower for k in ('pharmacy', 'medicine', 'drug', 'chemist')):
        return 'pharmacy_expenses'
    if any(k in label_lower for k in ('labour', 'labor', 'painting', 'denting', 'service charge')):
        return 'labour_charges'
    if re.search(r'\b(?:diagnostic|lab|pathology|x-ray|xray|mri|scan|blood)\b', label_lower):
        return 'diagnostic_charges'
    if any(k in label_lower for k in ('non-covered', 'non covered', 'consumable', 'toiletries')):
        return 'non_covered_expenses'
    if any(k in label_lower for k in ('parts', 'spare', 'bumper', 'panel', 'windscreen', 'windshield')):
        return 'parts_cost'
    if any(k in label_lower for k in ('flight', 'airfare', 'ticket')):
        return 'flight_expenses'
    if any(k in label_lower for k in ('hotel', 'lodging', 'accommodation')):
        return 'hotel_expenses'
    if any(k in label_lower for k in ('repair', 'restoration', 'contractor', 'replacement')):
        return 'repair_or_replacement_cost'
    return 'other'


def reconcile_documents(doc_extractions: list[dict], insurance_type: str = 'Health') -> dict:
    """
    Reconcile extracted fields across multiple uploaded documents for a single claim.
    - Deduplicates identical SHA-256 hashes and duplicate invoice numbers
    - Never sums subtotal + grand total
    - Tracks refunds separately from expenses
    - Flags conflicting totals or unreadable documents for manual confirmation
    """
    seen_hashes = set()
    seen_invoices = {}
    total_documented = Decimal('0.00')
    total_refunds = Decimal('0.00')
    merged_fields = {}
    field_evidence = {}
    claim_details = {}
    conflicts = []
    warnings = []
    requires_confirmation = False

    detail_keys = {
        'room_charges', 'hospital_days', 'icu_expenses', 'surgery_expenses',
        'doctor_charges', 'pharmacy_expenses', 'diagnostic_charges', 'non_covered_expenses',
        'parts_cost', 'labour_charges', 'idv', 'vehicle_registration',
        'flight_expenses', 'hotel_expenses', 'repair_or_replacement_cost',
    }

    # Count distinct billing documents by type to avoid counting both an estimate & an invoice or invoice & receipt of same amount
    billing_docs = [d for d in doc_extractions if d.get('file_valid') and (d.get('extracted_fields') or {}).get('total_bill_amount') is not None]

    for doc in doc_extractions:
        fname = doc.get('filename', 'document')
        fhash = doc.get('file_hash', '')
        ef = doc.get('extracted_fields') or {}
        ev = doc.get('evidence') or {}

        if not doc.get('file_valid') or doc.get('requires_manual_confirmation'):
            requires_confirmation = True
        if doc.get('has_conflict'):
            requires_confirmation = True
            for cn in (doc.get('conflict_notes') or []):
                conflicts.append(f"{fname}: {cn}")

        if fhash:
            if fhash in seen_hashes:
                warnings.append(f"Duplicate file skipped from totals: '{fname}' matches an already uploaded file hash.")
                requires_confirmation = True
                continue
            seen_hashes.add(fhash)

        doc_kind = ef.get('document_type', 'supporting_document')
        inv_no = ef.get('invoice_number')

        # Merge non-monetary metadata
        for meta_k in ('customer_name', 'invoice_date', 'admission_date', 'discharge_date', 'incident_date', 'invoice_number'):
            if meta_k in ef and meta_k not in merged_fields:
                merged_fields[meta_k] = ef[meta_k]
                field_evidence[meta_k] = {'value': ef[meta_k], 'source': fname, 'evidence': ev.get(meta_k, '')}

        # Track refunds separately
        if 'refund_amount' in ef:
            ref_dec = Decimal(str(ef['refund_amount'])).quantize(MONEY_QUANT, rounding=ROUND_HALF_UP)
            total_refunds = (total_refunds + ref_dec).quantize(MONEY_QUANT, rounding=ROUND_HALF_UP)
            field_evidence['refund_amount'] = {'value': float(total_refunds), 'source': fname, 'evidence': ev.get('refund_amount', '')}

        # Skip non-billing summaries or duplicate invoice numbers
        if doc_kind in ('discharge_summary', 'diagnostic_report', 'incident_report', 'refund_statement', 'prescription'):
            # Still copy hospital_days if extracted from discharge summary
            if 'hospital_days' in ef and 'hospital_days' not in claim_details:
                claim_details['hospital_days'] = ef['hospital_days']
                field_evidence['hospital_days'] = {'value': ef['hospital_days'], 'source': fname, 'evidence': ev.get('hospital_days', '')}
            continue

        if inv_no:
            inv_key = inv_no.strip().lower()
            if inv_key in seen_invoices:
                warnings.append(f"Duplicate invoice number '{inv_no}' in '{fname}' (already counted from '{seen_invoices[inv_key]}').")
                requires_confirmation = True
                continue
            seen_invoices[inv_key] = fname

        # If a receipt matches an already counted invoice total exactly, warn and don't double-count
        bill_amt = ef.get('total_bill_amount')
        if bill_amt is not None:
            bill_dec = Decimal(str(bill_amt)).quantize(MONEY_QUANT, rounding=ROUND_HALF_UP)
            if doc_kind == 'receipt' and any(
                (bd is not doc)
                and (bd.get('extracted_fields') or {}).get('document_type') == 'invoice'
                and Decimal(str((bd.get('extracted_fields') or {}).get('total_bill_amount', -1))).quantize(MONEY_QUANT) == bill_dec
                for bd in billing_docs
            ):
                warnings.append(f"Receipt '{fname}' matches invoice total ₹{float(bill_dec):,.2f}; avoided double-counting.")
                continue

            total_documented = (total_documented + bill_dec).quantize(MONEY_QUANT, rounding=ROUND_HALF_UP)
            field_evidence[f"bill_{fname}"] = {'value': float(bill_dec), 'source': fname, 'evidence': ev.get('total_bill_amount', '')}

        # Accumulate structured line-of-business expense fields
        for dk in detail_keys:
            if dk in ef:
                if dk in ('hospital_days', 'idv', 'vehicle_registration'):
                    claim_details[dk] = ef[dk]
                else:
                    claim_details[dk] = round(float(claim_details.get(dk, 0.0)) + float(ef[dk]), 2)
                field_evidence[dk] = {'value': claim_details[dk], 'source': fname, 'evidence': ev.get(dk, '')}

    if total_refunds > Decimal('0.00'):
        claim_details['refunds_received'] = float(total_refunds)

    return {
        'total_documented_expenses': float(total_documented),
        'suggested_claimed_amount': float(total_documented),
        'refund_amount_extracted': float(total_refunds),
        'extracted_fields': merged_fields,
        'claim_details': claim_details,
        'field_evidence': field_evidence,
        'conflicts': conflicts,
        'warnings': warnings,
        'requires_manual_confirmation': requires_confirmation or (total_documented == Decimal('0.00')),
    }
