"""
Agent 2: Document Verification Agent.

Validates file extensions, actual binary file signatures (PDF/JPEG/PNG/GIF/WEBP),
file size, empty or corrupted PDFs, SHA-256 hashes (duplicate file detection),
declared doc_type, extracted PDF text, and optional local OCR if available.
Never allows empty/corrupted files or filenames alone to confirm document authenticity.
Missing documents are reported as missing information, NOT proof of fraud.
"""

import hashlib
import logging
import os
from engines.taxonomy import get_document_checklist, normalize_category
from engines.document_extractor import (
    extract_document_text_and_fields,
    reconcile_documents,
    _run_tesseract_on_pil_image,
)

logger = logging.getLogger(__name__)

ALLOWED_EXTENSIONS = {'pdf', 'jpg', 'jpeg', 'png', 'gif', 'webp'}
MAX_FILE_SIZE_BYTES = 10 * 1024 * 1024


def _detect_magic_format(file_path: str) -> tuple[str, bool, str]:
    """Inspect file header bytes and PDF/Image readability on disk."""
    if not file_path or not os.path.exists(file_path):
        return 'unknown', True, 'File path not local on disk (metadata-only record)'

    size = os.path.getsize(file_path)
    if size == 0:
        return 'empty', False, 'File is 0 bytes (empty).'

    with open(file_path, 'rb') as f:
        header = f.read(16)

    if header.startswith(b'%PDF-'):
        try:
            import PyPDF2
            with open(file_path, 'rb') as pf:
                reader = PyPDF2.PdfReader(pf)
                if len(reader.pages) == 0:
                    return 'pdf', False, 'PDF contains zero pages.'
            return 'pdf', True, 'Valid PDF structure'
        except Exception as e:
            return 'pdf', False, f'Corrupted or unreadable PDF: {str(e)[:80]}'

    if header.startswith(b'\x89PNG\r\n\x1a\n'):
        return _verify_image_pil(file_path, 'png')
    if header.startswith(b'\xff\xd8\xff'):
        return _verify_image_pil(file_path, 'jpeg')
    if header.startswith((b'GIF87a', b'GIF89a')):
        return _verify_image_pil(file_path, 'gif')
    if header[:4] == b'RIFF' and header[8:12] == b'WEBP':
        return _verify_image_pil(file_path, 'webp')

    return 'mismatch_or_unsupported', False, 'File header does not match a valid PDF or supported image format.'


def _verify_image_pil(file_path: str, fmt: str) -> tuple[str, bool, str]:
    try:
        from PIL import Image
        with Image.open(file_path) as img:
            img.verify()
        return fmt, True, f'Valid {fmt.upper()} image'
    except Exception as e:
        return fmt, False, f'Corrupted {fmt.upper()} image: {str(e)[:80]}'


def _compute_sha256(file_path: str) -> str:
    if not file_path or not os.path.exists(file_path):
        return ''
    h = hashlib.sha256()
    with open(file_path, 'rb') as f:
        for chunk in iter(lambda: f.read(65536), b''):
            h.update(chunk)
    return h.hexdigest()


def _try_optional_ocr(file_path: str, ext: str) -> tuple[bool, str, str]:
    """Attempt local OCR via pytesseract ONLY if installed and Tesseract binary works."""
    if not file_path or not os.path.exists(file_path) or ext not in ('jpg', 'jpeg', 'png', 'gif', 'webp'):
        return False, 'not_applicable', ''
    try:
        import pytesseract
        from PIL import Image
        with Image.open(file_path) as img:
            text = pytesseract.image_to_string(img) or ''
        cleaned = ' '.join(text.split())
        if cleaned:
            return True, 'ocr_extracted', cleaned[:2000]
        return True, 'ocr_no_text', ''
    except ImportError:
        return False, 'ocr_not_installed', ''
    except Exception:
        return True, 'ocr_failed', ''


class DocumentAgent:
    """Validates document formats, hashes, extracted content, and category checklists."""

    def analyze(self, claim_data: dict, documents: list) -> dict:
        insurance_type = str(claim_data.get('insurance_type') or 'Health').strip()
        raw_cat = str(claim_data.get('claim_category') or '').strip()
        claim_category = normalize_category(insurance_type, raw_cat) or raw_cat
        documents = documents or []

        logger.info(f"[DocumentAgent] Validating {len(documents)} doc(s) for {insurance_type}/{claim_category}")

        doc_validations = []
        seen_hashes = {}
        duplicate_hashes = []

        for doc in documents:
            val = self._validate_document(doc)
            fhash = val.get('file_hash', '')
            if fhash:
                if fhash in seen_hashes:
                    val['is_duplicate_in_claim'] = True
                    val['duplicate_of'] = seen_hashes[fhash]
                    val['issues'].append(f"Duplicate file content matches '{seen_hashes[fhash]}' (SHA-256).")
                    duplicate_hashes.append({'hash': fhash, 'files': [seen_hashes[fhash], val['filename']]})
                else:
                    seen_hashes[fhash] = val['filename']
            doc_validations.append(val)

        valid_docs = [v for v in doc_validations if v['is_valid']]
        invalid_docs = [v for v in doc_validations if not v['is_valid']]

        checklist_defs = get_document_checklist(insurance_type, claim_category)
        checklist_status = []
        present_docs = []
        missing_docs = []

        for item in checklist_defs:
            name = item['name']
            doc_type_id = item['doc_type']
            keywords = item['keywords']
            is_core = item['core']

            matched_by_content = False
            matched_by_declared_or_name = False
            matched_files = []

            for v in valid_docs:
                text_l = (v.get('extracted_text') or '').lower()
                dtype_l = (v.get('doc_type') or '').lower()
                fname_l = (v.get('filename') or '').lower()

                content_hit = bool(text_l and any(kw in text_l for kw in keywords))
                declared_hit = (
                    doc_type_id.replace('_', ' ') in dtype_l
                    or name.lower() in dtype_l
                    or any(kw in dtype_l for kw in keywords)
                )
                name_hit = any(kw in fname_l for kw in keywords)

                if content_hit or v.get('verification_state') == 'verified_by_officer':
                    matched_by_content = True
                    matched_files.append(v['filename'])
                elif declared_hit or name_hit:
                    matched_by_declared_or_name = True
                    matched_files.append(v['filename'])

            if matched_by_content:
                item_status = 'content_recognized'
                present_docs.append(name)
            elif matched_by_declared_or_name:
                # Declared doc_type or filename matched, but content wasn't readable/extracted (e.g., image without OCR)
                item_status = 'pending_human_verification'
                present_docs.append(name)
            else:
                item_status = 'missing'
                if is_core:
                    missing_docs.append(name)

            checklist_status.append({
                'doc_type': doc_type_id,
                'name': name,
                'status': item_status,
                'is_core': is_core,
                'matched_files': matched_files,
            })

        core_items = [i for i in checklist_defs if i['core']]
        core_matched = [i for i in checklist_status if i['is_core'] and i['status'] != 'missing']
        completeness_ratio = len(core_matched) / max(len(core_items), 1)
        all_valid = all(v['is_valid'] for v in doc_validations) if doc_validations else True

        if len(documents) == 0:
            overall_status = 'missing'
            status_message = 'No documents uploaded. Core supporting documents are required.'
        elif not all_valid and len(valid_docs) == 0:
            overall_status = 'invalid'
            status_message = f"All {len(documents)} uploaded file(s) failed format/integrity validation."
        elif missing_docs or not all_valid:
            overall_status = 'partial'
            parts = []
            if missing_docs:
                parts.append(f"Missing core item(s): {', '.join(missing_docs[:2])}")
            if invalid_docs:
                parts.append(f"{len(invalid_docs)} unreadable/corrupted file(s) rejected")
            status_message = '; '.join(parts) + '.'
        else:
            has_unverified = any(i['status'] == 'pending_human_verification' for i in checklist_status if i['is_core'])
            if has_unverified:
                overall_status = 'pending_verification'
                status_message = f"All core items uploaded ({len(valid_docs)} valid file(s)); image/unparsed files require human verification."
            else:
                overall_status = 'complete'
                status_message = f"All core supporting documents validated and content recognized ({len(valid_docs)} file(s))."

        reconciliation = reconcile_documents([
            {
                'filename': v['filename'],
                'file_hash': v.get('file_hash', ''),
                'file_valid': v.get('is_valid', False),
                'extracted_fields': v.get('extracted_fields') or {},
                'evidence': v.get('evidence') or {},
                'has_conflict': v.get('has_conflict', False),
                'conflict_notes': v.get('conflict_notes') or [],
                'requires_manual_confirmation': v.get('verification_state') in ('pending_human_verification', 'content_unreadable'),
            }
            for v in doc_validations
        ], insurance_type=insurance_type)

        return {
            'status': 'success',
            'overall_status': overall_status,
            'status_message': status_message,
            'total_documents': len(documents),
            'valid_documents_count': len(valid_docs),
            'invalid_documents_count': len(invalid_docs),
            'duplicate_hashes': duplicate_hashes,
            'documents_validated': doc_validations,
            'reconciliation': reconciliation,
            'checklist': checklist_status,
            'present_documents': present_docs,
            'missing_documents': missing_docs,
            'required_documents': [i['name'] for i in core_items],
            'completeness_ratio': round(completeness_ratio, 2),
            'completeness_percent': round(completeness_ratio * 100, 1),
            'all_files_valid': all_valid,
            'note': 'Missing or unreadable documents represent missing information requiring follow-up, not proof of fraud.',
        }

    def _validate_document(self, doc: dict) -> dict:
        filename = doc.get('original_filename') or doc.get('filename') or ''
        declared_type = doc.get('doc_type') or doc.get('document_type') or 'Supporting Document'
        file_size = int(doc.get('file_size') or 0)
        upload_path = doc.get('upload_path') or ''
        extracted_text = str(doc.get('extracted_text') or '').strip()
        file_hash = str(doc.get('file_hash') or '').strip()

        issues = []
        ext = filename.rsplit('.', 1)[-1].lower() if '.' in filename else ''

        if ext not in ALLOWED_EXTENSIONS:
            issues.append(f"Extension '.{ext}' is not allowed.")
        if file_size > MAX_FILE_SIZE_BYTES:
            issues.append(f"File size {file_size / (1024*1024):.1f}MB exceeds 10MB limit.")

        has_local_file = bool(upload_path and os.path.exists(upload_path))
        detected_format = ext
        format_ok = True
        ocr_attempted = bool(doc.get('ocr_attempted', 0))
        ocr_status = doc.get('ocr_status') or 'not_applicable'

        if has_local_file:
            ext_res = extract_document_text_and_fields(upload_path, original_filename=filename, declared_doc_type=declared_type)
            file_hash = ext_res.get('file_hash') or file_hash or _compute_sha256(upload_path)
            format_ok = bool(ext_res.get('file_valid', False))
            detected_format = ext_res.get('extraction_method') or ext
            ocr_attempted = bool(ext_res.get('ocr_attempted', False))
            ocr_status = ext_res.get('ocr_status') or ocr_status
            if not format_ok:
                issues.extend(ext_res.get('issues') or ['Document failed format/integrity check.'])
            if ext_res.get('extracted_text') and not extracted_text:
                extracted_text = ext_res['extracted_text']
            extracted_fields = ext_res.get('extracted_fields') or {}
            evidence = ext_res.get('evidence') or {}
            has_conflict = bool(ext_res.get('has_conflict', False))
            conflict_notes = ext_res.get('conflict_notes') or []
        else:
            extracted_fields = doc.get('extracted_fields') if isinstance(doc.get('extracted_fields'), dict) else {}
            evidence = doc.get('evidence_json') if isinstance(doc.get('evidence_json'), dict) else {}
            has_conflict = False
            conflict_notes = []
            # Metadata-only (e.g. unit test mock doc): reject 0-byte when explicit size=0
            if 'file_size' in doc and file_size == 0:
                issues.append("File size is 0 bytes (empty).")

        is_valid = len(issues) == 0
        if not is_valid:
            verification_state = 'content_unreadable'
        elif doc.get('validation_status') == 'verified_by_officer':
            verification_state = 'verified_by_officer'
        elif extracted_text:
            verification_state = 'content_recognized'
        elif has_local_file or format_ok:
            verification_state = 'pending_human_verification' if ext in ('jpg', 'jpeg', 'png', 'gif', 'webp') else 'format_validated'
        else:
            verification_state = 'uploaded'

        return {
            'id': doc.get('id'),
            'filename': filename,
            'doc_type': declared_type,
            'file_type': doc.get('file_type') or ext,
            'detected_format': detected_format,
            'file_size_kb': round(file_size / 1024, 1),
            'extension': ext,
            'file_hash': file_hash,
            'extracted_text': extracted_text,
            'has_extracted_text': bool(extracted_text),
            'extracted_fields': extracted_fields,
            'evidence': evidence,
            'has_conflict': has_conflict,
            'conflict_notes': conflict_notes,
            'ocr_attempted': ocr_attempted,
            'ocr_status': ocr_status,
            'verification_state': verification_state,
            'is_valid': is_valid,
            'issues': issues,
        }
