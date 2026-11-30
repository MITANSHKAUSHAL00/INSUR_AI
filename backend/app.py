"""
Flask Application — InsurAI Multi-Agent AI Insurance Claim Assistant (v2.1)
Supports:
- Role-based Customer & Officer portals (HMAC bearer tokens + salted password hashes)
- Local PyMuPDF + optional Tesseract OCR document extraction & invoice reconciliation
- 3-step automated claim submission & 7-agent workflow
- Decimal/Paise deterministic calculations & atomic SQLite settlements
Note: Local educational demonstration configuration (localhost-only).
"""

import hashlib
import json
import logging
import os
import re
import shutil
import sys
import tempfile
import uuid
from datetime import datetime
from pathlib import Path

from dotenv import load_dotenv
from flask import Flask, g, jsonify, request, send_from_directory
from flask_cors import CORS
from werkzeug.utils import secure_filename

if sys.platform == 'win32':
    try:
        sys.stdout.reconfigure(encoding='utf-8')
        sys.stderr.reconfigure(encoding='utf-8')
    except Exception:
        pass

BASE_DIR = Path(__file__).resolve().parent
if str(BASE_DIR) not in sys.path:
    sys.path.insert(0, str(BASE_DIR))

IS_VERCEL = bool(os.environ.get('VERCEL') or os.environ.get('VERCEL_ENV'))

load_dotenv(dotenv_path=BASE_DIR / '.env')

_log_handlers = [logging.StreamHandler(sys.stdout)]
if not IS_VERCEL and os.access(BASE_DIR, os.W_OK):
    try:
        _log_handlers.append(logging.FileHandler(BASE_DIR / 'app.log', encoding='utf-8'))
    except OSError:
        pass

logging.basicConfig(
    level=logging.INFO,
    format='%(asctime)s [%(levelname)s] %(name)s: %(message)s',
    handlers=_log_handlers,
)
logger = logging.getLogger(__name__)

app = Flask(__name__)
_LOCAL_ORIGINS = [
    f"http://{host}:{port}"
    for host in ("localhost", "127.0.0.1")
    for port in (*range(5173, 5185), 4173, 3000)
]
CORS(
    app,
    resources={
        r"/api/*": {
            "origins": _LOCAL_ORIGINS,
            "allow_headers": ["Content-Type", "Authorization", "X-Operator-Key"],
        }
    },
)

UPLOAD_FOLDER = (
    os.path.join(tempfile.gettempdir(), 'insurai_uploads')
    if IS_VERCEL
    else str(BASE_DIR / 'uploads')
)
ALLOWED_EXTENSIONS = {'pdf', 'jpg', 'jpeg', 'png', 'gif', 'webp'}
MAX_CONTENT_LENGTH = 4 * 1024 * 1024 if IS_VERCEL else 50 * 1024 * 1024

app.config['UPLOAD_FOLDER'] = UPLOAD_FOLDER
app.config['MAX_CONTENT_LENGTH'] = MAX_CONTENT_LENGTH
os.makedirs(UPLOAD_FOLDER, exist_ok=True)

import database as db
db.init_db()

import auth
import gemini_service
gemini_service.init_gemini()

from controller import ClaimController
from engines.taxonomy import (
    INSURANCE_TYPES,
    CANONICAL_CATEGORIES,
    DOCUMENT_CHECKLISTS,
    normalize_category,
)
from engines.validation_engine import (
    ValidationError,
    to_paise,
    paise_to_float,
    validate_positive_money,
    validate_non_negative_money,
    validate_date_iso,
)
from engines.financial_engine import calculate_claim_payout
from engines.document_extractor import (
    extract_document_text_and_fields,
    reconcile_documents,
    get_ocr_status,
)
from ml.predict import predict_claim, get_ml_status, get_ml_metrics, reload_models
from ml.preprocess import ML_DIR, CONFUSION_MATRIX_PATH

controller = ClaimController()


@app.before_request
def _ensure_ephemeral_db():
    if db.is_ephemeral_storage():
        db.ensure_db_ready()


def allowed_file(filename: str) -> bool:
    return '.' in filename and filename.rsplit('.', 1)[1].lower() in ALLOWED_EXTENSIONS


def success_response(data: dict, status_code: int = 200):
    return jsonify({'success': True, 'data': data}), status_code


def error_response(message: str, status_code: int = 400, details: dict = None):
    resp = {'success': False, 'error': message}
    if details:
        resp['details'] = details
    return jsonify(resp), status_code


def _user_owns_claim(user: dict, claim: dict) -> bool:
    if not user or not claim:
        return False
    if user.get('role') == 'officer':
        return True
    if claim.get('submitted_by_user_id') is not None and int(claim['submitted_by_user_id']) == int(user['id']):
        return True
    if claim.get('submitted_by_username') and claim['submitted_by_username'].lower() == user['username'].lower():
        return True
    # Match legacy/demo claims by customer_name (stripping [DEMO] marker)
    u_name = re.sub(r'\s*\[DEMO\]\s*', '', str(user.get('full_name') or ''), flags=re.I).strip().lower()
    c_name = str(claim.get('customer_name') or '').strip().lower()
    return bool(u_name and c_name and u_name == c_name)


def _parse_claim_details(raw) -> dict:
    if raw is None or raw == '':
        return {}
    if isinstance(raw, dict):
        return raw
    if isinstance(raw, str):
        try:
            parsed = json.loads(raw)
            if not isinstance(parsed, dict):
                raise ValidationError('claim_details', "claim_details must be a JSON object.")
            return parsed
        except json.JSONDecodeError:
            raise ValidationError('claim_details', "claim_details contains invalid JSON.")
    raise ValidationError('claim_details', "Invalid claim_details format.")


def _parse_json_obj(raw, field_name: str = 'json') -> dict:
    if raw is None or raw == '':
        return {}
    if isinstance(raw, dict):
        return raw
    if isinstance(raw, str):
        try:
            parsed = json.loads(raw)
            return parsed if isinstance(parsed, dict) else {}
        except json.JSONDecodeError:
            raise ValidationError(field_name, f"{field_name} contains invalid JSON.")
    return {}


def validate_claim_input(form: dict) -> tuple[bool, list]:
    errors = []
    required_fields = ['customer_name', 'insurance_type', 'claim_category', 'incident_date', 'claimed_amount', 'description']
    for field in required_fields:
        val = form.get(field)
        if isinstance(val, str):
            val = val.strip()
        if val is None or val == '':
            errors.append(f"Field '{field}' is required.")

    ins_type = str(form.get('insurance_type') or '').strip()
    if ins_type and ins_type not in INSURANCE_TYPES:
        errors.append(f"insurance_type must be one of: {INSURANCE_TYPES}")

    try:
        if form.get('claimed_amount') not in (None, ''):
            validate_positive_money(form.get('claimed_amount'), 'claimed_amount')
    except ValidationError as ve:
        errors.append(ve.message)

    for opt_field in ('supported_amount', 'deductible', 'other_reimbursements'):
        if form.get(opt_field) not in (None, ''):
            try:
                validate_non_negative_money(form.get(opt_field), opt_field)
            except ValidationError as ve:
                errors.append(f"{opt_field}: {ve.message}")

    if form.get('incident_date'):
        try:
            validate_date_iso(str(form.get('incident_date')), 'incident_date')
        except ValidationError as ve:
            errors.append(ve.message)

    name = str(form.get('customer_name') or '').strip()
    if name and (len(name) < 2 or len(name) > 100):
        errors.append("customer_name must be between 2 and 100 characters.")

    desc = str(form.get('description') or '').strip()
    if desc and len(desc) < 10:
        errors.append("description must be at least 10 characters.")

    return len(errors) == 0, errors


def _persist_extracted_file_for_claim(claim_id: int, file_path: str, original_name: str, unique_name: str, doc_type: str = 'Supporting Document') -> tuple[dict, dict]:
    file_size = os.path.getsize(file_path)
    file_ext = original_name.rsplit('.', 1)[-1].lower() if '.' in original_name else ''
    ext_res = extract_document_text_and_fields(file_path, original_filename=original_name, declared_doc_type=doc_type)

    doc_record = {
        'claim_id': claim_id,
        'doc_type': doc_type or 'Supporting Document',
        'filename': unique_name,
        'original_filename': original_name,
        'file_type': file_ext,
        'file_size': file_size,
        'upload_path': file_path,
        'extracted_text': (ext_res.get('extracted_text') or '')[:4000],
        'file_hash': ext_res.get('file_hash') or '',
        'validation_status': ext_res.get('validation_status') or 'uploaded',
        'ocr_attempted': 1 if ext_res.get('ocr_attempted') else 0,
        'ocr_status': ext_res.get('ocr_status') or 'not_applicable',
        'extracted_fields': ext_res.get('extracted_fields') or {},
        'evidence_json': ext_res.get('evidence') or {},
        'extraction_method': ext_res.get('extraction_method') or '',
    }
    doc_id = db.save_document(doc_record)
    summary = {
        'id': doc_id,
        'filename': original_name,
        'doc_type': doc_record['doc_type'],
        'size': file_size,
        'file_hash': doc_record['file_hash'],
        'validation_status': doc_record['validation_status'],
        'extraction_method': doc_record['extraction_method'],
        'ocr_status': doc_record['ocr_status'],
        'format_valid': bool(ext_res.get('file_valid', False)),
        'extracted_fields': ext_res.get('extracted_fields') or {},
        'issues': ext_res.get('issues') or [],
    }
    return summary, ext_res


def _save_uploaded_file(claim_id: int, file_obj, doc_type: str = 'Supporting Document') -> tuple[dict, dict]:
    original_name = file_obj.filename
    safe_name = secure_filename(original_name) or 'document'
    unique_name = f"{claim_id}_{datetime.now().strftime('%Y%m%d_%H%M%S_%f')}_{safe_name}"
    file_path = os.path.join(app.config['UPLOAD_FOLDER'], unique_name)
    file_obj.save(file_path)
    return _persist_extracted_file_for_claim(claim_id, file_path, original_name, unique_name, doc_type=doc_type)


def _staged_dir() -> str:
    d = os.path.join(app.config['UPLOAD_FOLDER'], '_staged')
    os.makedirs(d, exist_ok=True)
    return d


# ─── AUTHENTICATION & ROLE ROUTES ─────────────────────────────────────────────

@app.route('/api/auth/demo-accounts', methods=['GET'])
def list_demo_accounts():
    """Return educational demo accounts for the login switcher (never exposes password hashes)."""
    return success_response({
        'accounts': [
            {'username': 'customer', 'role': 'customer', 'full_name': 'Demo Customer [DEMO]', 'hint': 'Standard demo customer (all 4 demo policies assigned)'},
            {'username': 'ananya', 'role': 'customer', 'full_name': 'Ananya Deshmukh [DEMO]', 'hint': 'Health policyholder'},
            {'username': 'officer', 'role': 'officer', 'full_name': 'Senior Claims Officer [DEMO]', 'hint': 'Policy config, document verification, approval & settlement'},
        ],
        'security_notice': 'Educational local demonstration authentication using salted password hashes and HMAC bearer tokens.',
    })


@app.route('/api/auth/login', methods=['POST'])
def auth_login():
    data = request.get_json(silent=True) or {}
    username = str(data.get('username') or '').strip().lower()
    password = str(data.get('password') or '')
    user_with_hash = db.get_user_by_username(username, include_hash=True)
    if not user_with_hash or not auth.verify_password(password, user_with_hash.get('password_hash', '')):
        return error_response("Invalid username or password.", 401)
    if not user_with_hash.get('is_active', 1):
        return error_response("Account is inactive.", 403)

    safe_user = db.get_user_by_id(user_with_hash['id'])
    token = auth.issue_token(safe_user)
    return success_response({'token': token, 'user': safe_user})


@app.route('/api/auth/register', methods=['POST'])
def auth_register():
    """Register a new customer account. Self-registration is strictly restricted to 'customer' role."""
    data = request.get_json(silent=True) or {}
    try:
        user = db.create_user(
            username=data.get('username', ''),
            full_name=data.get('full_name', ''),
            password=data.get('password', ''),
            role='customer',  # Never permit self-registration as officer
            email=data.get('email', ''),
        )
        token = auth.issue_token(user)
        return success_response({'token': token, 'user': user}, 201)
    except ValidationError as ve:
        return error_response(ve.message, 400, {'field': ve.field})


@app.route('/api/auth/me', methods=['GET'])
@auth.require_auth()
def auth_me():
    return success_response({'user': g.current_user})


@app.route('/api/customers', methods=['GET'])
@auth.require_auth(['officer'])
def list_customers_endpoint():
    return success_response({'customers': db.list_customers()})


# ─── SYSTEM, OCR, TAXONOMY & ML ROUTES ────────────────────────────────────────

@app.route('/api/health', methods=['GET'])
def health_check():
    gemini_info = gemini_service.get_status()
    ml_info = get_ml_status()
    ocr_info = get_ocr_status()
    op_key_info = auth.get_operator_key_status()
    ephemeral = db.is_ephemeral_storage()
    return success_response({
        'status': 'healthy',
        'timestamp': datetime.now().isoformat(),
        'agent_count': controller.get_registered_agents_count(),
        'registered_agents': controller.get_registered_agents_info(),
        'ml_ready': ml_info['ml_ready'],
        'ml_status': ml_info,
        'ocr_status': ocr_info,
        'engines_ready': True,
        'gemini_available': gemini_info['available'],
        'gemini_status': gemini_info['status'],
        'gemini_status_label': gemini_info['status_label'],
        'gemini_status_detail': gemini_info['status_detail'],
        'gemini_model': gemini_info['model'],
        'mode': 'local-ml-and-rules' + ('+gemini-narrative' if gemini_info['available'] else ''),
        'local_demo_mode': auth.is_local_demo_mode(),
        'hosted_deployment': auth.is_hosted_deployment(),
        'persistence_mode': 'ephemeral-tmp-demo' if ephemeral else 'local-sqlite',
        'ephemeral_storage': ephemeral,
        'operator_key_required': op_key_info['required'],
        'operator_key_configured': op_key_info['configured'],
        'max_upload_mb': round(app.config['MAX_CONTENT_LENGTH'] / (1024 * 1024), 1),
        'auth_required': not auth.is_local_demo_mode() and not auth.is_hosted_deployment(),
        'security_notice': (
            'Hosted ephemeral demo mode (/tmp SQLite; resets across serverless containers). Operator actions protected via INSURAI_OPERATOR_KEY.'
            if ephemeral
            else 'Running in localhost-only demonstration mode.'
        ),
        'version': '2.1.0',
    })


@app.route('/api/ocr/status', methods=['GET'])
def ocr_status_endpoint():
    return success_response(get_ocr_status())


@app.route('/api/taxonomy', methods=['GET'])
def get_taxonomy():
    return success_response({
        'insurance_types': INSURANCE_TYPES,
        'categories': CANONICAL_CATEGORIES,
        'checklists': DOCUMENT_CHECKLISTS,
    })


@app.route('/api/agents', methods=['GET'])
def list_agents():
    return success_response({
        'count': controller.get_registered_agents_count(),
        'agents': controller.get_registered_agents_info(),
    })


@app.route('/api/ml/status', methods=['GET'])
def ml_status_endpoint():
    return success_response(get_ml_status())


@app.route('/api/ml/metrics', methods=['GET'])
def ml_metrics_endpoint():
    metrics = get_ml_metrics()
    if not metrics:
        return error_response("ML training metrics not found. Run backend/ml/train_model.py first.", 404)
    return success_response(metrics)


@app.route('/api/ml/confusion-matrix', methods=['GET'])
def ml_confusion_matrix_image():
    if not CONFUSION_MATRIX_PATH.exists():
        return error_response("Confusion matrix plot not generated yet.", 404)
    return send_from_directory(str(ML_DIR), CONFUSION_MATRIX_PATH.name)


@app.route('/api/ml/predict', methods=['POST'])
def ml_predict_endpoint():
    data = request.get_json(silent=True) or {}
    description = str(data.get('description') or '').strip()
    submitted_type = str(data.get('insurance_type') or '').strip()
    if not description:
        return error_response("Field 'description' is required for ML prediction.", 400)
    pred = predict_claim(description, submitted_insurance_type=submitted_type)
    if not pred.get('available'):
        return error_response(pred.get('error', 'Local ML model unavailable.'), 503)
    return success_response(pred)


@app.route('/api/gemini/status', methods=['GET'])
def gemini_status():
    return success_response(gemini_service.get_status())


@app.route('/api/gemini/test', methods=['POST', 'GET'])
@auth.require_operator_access()
def test_gemini():
    result = gemini_service.test_connection()
    return jsonify({'success': result.get('success', False), 'data': result})


# ─── STEP 2 DOCUMENT EXTRACTION & RECONCILIATION ──────────────────────────────

@app.route('/api/documents/extract', methods=['POST'])
@auth.require_auth()
def extract_documents_endpoint():
    """
    Stage uploaded documents, run PyMuPDF/Tesseract OCR extraction & invoice reconciliation,
    and run local ML classification on description + extracted document text.
    """
    files = request.files.getlist('documents') or request.files.getlist('files') or []
    if not files:
        return error_response("Upload at least one PDF or image document to extract.", 400)

    policy_number = str(request.form.get('policy_number') or '').strip()
    description = str(request.form.get('description') or '').strip()
    doc_types_raw = request.form.getlist('doc_types')
    default_doc_type = str(request.form.get('doc_type') or 'Supporting Document')

    policy = db.get_policy(policy_number) if policy_number else None
    ins_type = (policy or {}).get('insurance_type') or str(request.form.get('insurance_type') or 'Health').strip()

    staged_dir = _staged_dir()
    extractions = []
    staged_files = []

    for idx, f in enumerate(files):
        if not f or not f.filename:
            continue
        if not allowed_file(f.filename):
            extractions.append({
                'stage_id': None,
                'filename': f.filename,
                'file_valid': False,
                'validation_status': 'unsupported_extension',
                'issues': [f"Unsupported file extension for '{f.filename}'."],
                'extracted_fields': {},
                'evidence': {},
            })
            continue

        stage_id = uuid.uuid4().hex
        safe_name = secure_filename(f.filename) or 'document'
        stored_name = f"{stage_id}_{safe_name}"
        stage_path = os.path.join(staged_dir, stored_name)
        f.save(stage_path)

        dt = doc_types_raw[idx] if idx < len(doc_types_raw) and doc_types_raw[idx] else default_doc_type
        ext_res = extract_document_text_and_fields(stage_path, original_filename=f.filename, declared_doc_type=dt)
        ext_res['stage_id'] = stage_id
        extractions.append(ext_res)
        staged_files.append({
            'stage_id': stage_id,
            'stored_name': stored_name,
            'original_filename': f.filename,
            'doc_type': dt,
            'owner_user_id': g.current_user['id'],
        })

    # Persist lightweight stage metadata manifest so Step 3 can consume staged files securely
    for sf in staged_files:
        meta_path = os.path.join(staged_dir, f"{sf['stage_id']}.json")
        with open(meta_path, 'w', encoding='utf-8') as mf:
            json.dump(sf, mf)

    reconciled = reconcile_documents(extractions, insurance_type=ins_type)
    combined_text = (description + " " + " ".join((e.get('extracted_text') or '')[:600] for e in extractions)).strip()
    ml_pred = predict_claim(description or combined_text, submitted_insurance_type=ins_type) if (description or combined_text) else {'available': False}

    return success_response({
        'ocr_status': get_ocr_status(),
        'documents': [
            {
                'stage_id': e.get('stage_id'),
                'filename': e.get('filename'),
                'file_valid': e.get('file_valid'),
                'file_hash': e.get('file_hash'),
                'validation_status': e.get('validation_status'),
                'extraction_method': e.get('extraction_method'),
                'ocr_attempted': e.get('ocr_attempted'),
                'ocr_status': e.get('ocr_status'),
                'is_scanned': e.get('is_scanned', False),
                'extracted_text': (e.get('extracted_text') or '')[:2000],
                'extracted_fields': e.get('extracted_fields') or {},
                'evidence': e.get('evidence') or {},
                'itemized_expenses': e.get('itemized_expenses') or [],
                'has_conflict': e.get('has_conflict', False),
                'conflict_notes': e.get('conflict_notes') or [],
                'requires_manual_confirmation': e.get('requires_manual_confirmation', False),
                'issues': e.get('issues') or [],
            }
            for i, e in enumerate(extractions)
        ],
        'staged_ids': [sf['stage_id'] for sf in staged_files],
        'reconciliation': reconciled,
        'ml_classification': ml_pred,
    })


# ─── POLICIES ROUTES (RBAC ENFORCED) ──────────────────────────────────────────

@app.route('/api/policies', methods=['GET'])
@auth.require_auth()
def get_policies_endpoint():
    try:
        policies = db.get_policies_for_user(g.current_user)
        return success_response({'policies': policies, 'count': len(policies)})
    except Exception as e:
        return error_response(f"Failed to fetch policies: {e}", 500)


@app.route('/api/policies/<policy_number>', methods=['GET'])
@auth.require_auth()
def get_single_policy_endpoint(policy_number: str):
    try:
        policy = db.get_policy(policy_number)
        if not policy:
            return error_response(f"Policy '{policy_number}' not found", 404)
        if not db.is_policy_assigned_to_user(policy_number, g.current_user):
            return error_response("Forbidden: This policy is not assigned to your customer account.", 403)
        return success_response({'policy': policy})
    except Exception as e:
        return error_response(f"Failed to fetch policy: {e}", 500)


@app.route('/api/policies', methods=['POST'])
@auth.require_operator_access()
def create_or_configure_policy():
    data = request.get_json(silent=True) or {}
    try:
        saved = db.save_policy(
            data,
            changed_by=g.current_user['username'],
            change_reason=str(data.get('change_reason') or 'Demo policy created/updated by officer'),
        )
        if data.get('assign_to_username'):
            db.assign_policy_to_user(saved['policy_number'], data['assign_to_username'], assigned_by=g.current_user['username'])
        return success_response({'policy': saved, 'message': f"Policy {saved['policy_number']} saved (v{saved['version']})."}, 201)
    except ValidationError as ve:
        return error_response(str(ve), 400, {'field': ve.field})
    except Exception as e:
        return error_response(f"Failed to save policy: {e}", 500)


@app.route('/api/policies/<policy_number>', methods=['PUT'])
@auth.require_operator_access()
def update_policy_endpoint(policy_number: str):
    existing = db.get_policy(policy_number)
    if not existing:
        return error_response(f"Policy '{policy_number}' not found", 404)
    data = request.get_json(silent=True) or {}
    merged = {**existing, **data, 'policy_number': policy_number}
    try:
        saved = db.save_policy(
            merged,
            changed_by=g.current_user['username'],
            change_reason=str(data.get('change_reason') or 'Policy configuration updated by officer'),
        )
        return success_response({'policy': saved, 'message': f"Policy {policy_number} updated to v{saved['version']}."})
    except ValidationError as ve:
        return error_response(str(ve), 400, {'field': ve.field})
    except Exception as e:
        return error_response(f"Failed to update policy: {e}", 500)


@app.route('/api/policies/<policy_number>/assign', methods=['POST'])
@auth.require_operator_access()
def assign_policy_endpoint(policy_number: str):
    data = request.get_json(silent=True) or {}
    username = str(data.get('username') or '').strip()
    try:
        res = db.assign_policy_to_user(policy_number, username, assigned_by=g.current_user['username'])
        return success_response({**res, 'message': f"Assigned {policy_number} to '{res['username']}'."})
    except ValidationError as ve:
        return error_response(ve.message, 400, {'field': ve.field})


@app.route('/api/policies/parse-pdf', methods=['POST'])
@auth.require_operator_access()
def parse_policy_pdf_endpoint():
    """Extract proposed policy terms from an uploaded policy PDF; requires officer confirmation before saving."""
    f = request.files.get('file') or request.files.get('document')
    if not f or not f.filename or not allowed_file(f.filename):
        return error_response("Upload a valid policy PDF or image.", 400)
    tmp_path = os.path.join(_staged_dir(), f"pol_{uuid.uuid4().hex}_{secure_filename(f.filename)}")
    f.save(tmp_path)
    try:
        ext_res = extract_document_text_and_fields(tmp_path, original_filename=f.filename)
        txt = ext_res.get('extracted_text') or ''
        proposed = {}
        m_pol = re.search(r'(?:policy\s*(?:no\.?|number))\s*[:\-]?\s*([A-Z0-9\-]{4,30})', txt, re.I)
        if m_pol:
            proposed['policy_number'] = m_pol.group(1).upper()
        m_lim = re.search(r'(?:sum\s*insured|coverage\s*limit)\s*[:\-]?\s*(?:₹|Rs\.?|INR)?\s*([0-9,]+(?:\.[0-9]{1,2})?)', txt, re.I)
        if m_lim:
            proposed['coverage_limit'] = float(m_lim.group(1).replace(',', ''))
        m_ded = re.search(r'(?:deductible)\s*[:\-]?\s*(?:₹|Rs\.?|INR)?\s*([0-9,]+(?:\.[0-9]{1,2})?)', txt, re.I)
        if m_ded:
            proposed['deductible'] = float(m_ded.group(1).replace(',', ''))
        if ext_res['extracted_fields'].get('customer_name'):
            proposed['policy_holder'] = ext_res['extracted_fields']['customer_name']
        return success_response({
            'proposed_terms': proposed,
            'extracted_text': txt[:2000],
            'requires_officer_confirmation': True,
            'note': 'Proposed policy terms extracted from PDF. Officer confirmation required before saving to SQLite.',
        })
    finally:
        try:
            os.remove(tmp_path)
        except Exception:
            pass


# ─── CLAIMS & PAYOUT PREVIEW ROUTES ───────────────────────────────────────────

@app.route('/api/claims/preview-payout', methods=['POST'])
@auth.require_auth()
def preview_payout_endpoint():
    """Preview estimated payout using exact PolicyAgent + financial_engine pipeline."""
    data = request.get_json(silent=True) or {}
    try:
        claim_details = _parse_claim_details(data.get('claim_details'))
        ins_type = str(data.get('insurance_type') or '').strip()
        if ins_type not in INSURANCE_TYPES:
            return error_response(f"insurance_type must be one of: {INSURANCE_TYPES}", 400)

        claimed_dec = validate_positive_money(data.get('claimed_amount'), 'claimed_amount')
        validate_date_iso(str(data.get('incident_date') or ''), 'incident_date')

        preview_claim = {
            **data,
            'insurance_type': ins_type,
            'claim_category': normalize_category(ins_type, str(data.get('claim_category') or '')) or data.get('claim_category', ''),
            'claimed_amount': float(claimed_dec),
            'claim_details': claim_details,
            'documents': data.get('documents') if data.get('documents') is not None else [{'id': 0, 'doc_type': 'Preview'}],
        }
        policy_res = controller.policy_agent.analyze(preview_claim, documents=preview_claim['documents'])
        billing_res = calculate_claim_payout(preview_claim, policy_res)
        return success_response({
            'policy_verification': policy_res,
            'financial_calculation': billing_res,
            'estimated_payout': billing_res['estimated_payout'],
            'estimated_payout_paise': billing_res['estimated_payout_paise'],
            'coverage_outcome': policy_res['coverage_outcome'],
        })
    except ValidationError as ve:
        return error_response(str(ve), 400, {'field': ve.field})
    except Exception as e:
        logger.error(f"[API] preview_payout error: {e}", exc_info=True)
        return error_response(f"Failed to calculate preview payout: {e}", 500)


@app.route('/api/claims', methods=['GET'])
@auth.require_auth()
def list_claims():
    try:
        all_claims = db.get_all_claims()
        if g.current_user['role'] == 'officer':
            claims = all_claims
        else:
            claims = [c for c in all_claims if _user_owns_claim(g.current_user, c)]
        return success_response({'claims': claims, 'total': len(claims)})
    except Exception as e:
        return error_response(f"Failed to fetch claims: {e}", 500)


@app.route('/api/claims', methods=['POST'])
@auth.require_auth()
def create_claim():
    """
    Create a new claim, process uploaded/staged documents, record extracted values & customer corrections,
    and optionally execute the 7-agent workflow automatically.
    Customers cannot inject authoritative status, approved_payout, or policy terms.
    """
    try:
        if request.is_json:
            form = dict(request.get_json() or {})
        else:
            form = request.form.to_dict() if request.form else dict(request.get_json(silent=True) or {})

        # Never allow customer to dictate authoritative status or payouts
        for forbidden in ('status', 'approved_payout', 'estimated_payout', 'settled_payout', 'coverage_outcome'):
            form.pop(forbidden, None)

        # Default customer_name from authenticated customer if omitted
        if not form.get('customer_name') and g.current_user.get('role') == 'customer':
            form['customer_name'] = re.sub(r'\s*\[DEMO\]\s*', '', g.current_user['full_name'], flags=re.I).strip()

        is_valid, errors = validate_claim_input(form)
        if not is_valid:
            return error_response("Validation failed", 400, {'validation_errors': errors})

        claim_details = _parse_claim_details(form.get('claim_details'))
        extracted_data = _parse_json_obj(form.get('extracted_data'), 'extracted_data')
        customer_corrections = _parse_json_obj(form.get('customer_corrections'), 'customer_corrections')
        ins_type = str(form['insurance_type']).strip()
        raw_cat = str(form['claim_category']).strip()
        norm_cat = normalize_category(ins_type, raw_cat) or raw_cat

        claim_data = {
            'claim_number': (form.get('claim_number') or '').strip() or db.generate_claim_number(),
            'customer_name': str(form['customer_name']).strip(),
            'contact_email': str(form.get('contact_email') or g.current_user.get('email') or '').strip(),
            'contact_phone': str(form.get('contact_phone') or '').strip(),
            'insurance_type': ins_type,
            'claim_category': norm_cat,
            'policy_number': str(form.get('policy_number') or '').strip(),
            'incident_date': str(form['incident_date']).strip(),
            'claimed_amount': form['claimed_amount'],
            'supported_amount': form.get('supported_amount'),
            'other_reimbursements': form.get('other_reimbursements', 0),
            'airline_refund_status': form.get('airline_refund_status', 'none'),
            'deductible': 0,  # Authoritative deductible always comes from SQLite policy record
            'payout_notes': str(form.get('payout_notes') or '').strip(),
            'description': str(form['description']).strip(),
            'claim_details': claim_details,
            'submitted_by_user_id': g.current_user['id'],
            'submitted_by_username': g.current_user['username'],
            'total_documented_expenses': form.get('total_documented_expenses') or 0,
            'extracted_data': extracted_data,
            'customer_corrections': customer_corrections,
            'extraction_confirmed': bool(str(form.get('extraction_confirmed', '')).lower() in ('1', 'true', 'yes')),
        }

        claim_id = db.create_claim(claim_data)

        uploaded_docs = []
        extractions = []
        files = []
        if request.files:
            files = request.files.getlist('documents') or request.files.getlist('files') or []
        doc_types_raw = request.form.getlist('doc_types') if request.form else []
        default_doc_type = (request.form.get('doc_type') if request.form else None) or 'Supporting Document'

        for idx, f in enumerate(files):
            if f and f.filename:
                if not allowed_file(f.filename):
                    continue
                dt = doc_types_raw[idx] if idx < len(doc_types_raw) and doc_types_raw[idx] else default_doc_type
                doc_sum, ext_res = _save_uploaded_file(claim_id, f, doc_type=dt)
                uploaded_docs.append(doc_sum)
                extractions.append(ext_res)

        # Also attach any staged files from Step 2 (/api/documents/extract)
        staged_ids_raw = form.get('staged_ids')
        staged_ids = []
        if isinstance(staged_ids_raw, list):
            staged_ids = staged_ids_raw
        elif isinstance(staged_ids_raw, str) and staged_ids_raw.strip():
            try:
                parsed_ids = json.loads(staged_ids_raw)
                staged_ids = parsed_ids if isinstance(parsed_ids, list) else [s.strip() for s in staged_ids_raw.split(',') if s.strip()]
            except Exception:
                staged_ids = [s.strip() for s in staged_ids_raw.split(',') if s.strip()]

        staged_dir = _staged_dir()
        for sid in staged_ids:
            meta_path = os.path.join(staged_dir, f"{secure_filename(str(sid))}.json")
            if not os.path.exists(meta_path):
                continue
            with open(meta_path, 'r', encoding='utf-8') as mf:
                sf = json.load(mf)
            if int(sf.get('owner_user_id', -1)) != int(g.current_user['id']) and g.current_user['role'] != 'officer':
                continue
            src_path = os.path.join(staged_dir, sf['stored_name'])
            if os.path.exists(src_path):
                dest_name = f"{claim_id}_{datetime.now().strftime('%Y%m%d_%H%M%S_%f')}_{secure_filename(sf['original_filename'])}"
                dest_path = os.path.join(app.config['UPLOAD_FOLDER'], dest_name)
                shutil.move(src_path, dest_path)
                doc_sum, ext_res = _persist_extracted_file_for_claim(
                    claim_id, dest_path, sf['original_filename'], dest_name, doc_type=sf.get('doc_type', 'Supporting Document')
                )
                uploaded_docs.append(doc_sum)
                extractions.append(ext_res)
            try:
                os.remove(meta_path)
            except Exception:
                pass

        # Reconcile documented expenses if files were attached and total_documented_expenses wasn't already supplied
        if extractions:
            rec = reconcile_documents(extractions, insurance_type=ins_type)
            conn = db.get_connection()
            try:
                doc_exp = rec['total_documented_expenses']
                conn.execute(
                    """
                    UPDATE claims SET total_documented_expenses = ?, total_documented_expenses_paise = ?
                    WHERE id = ?
                    """,
                    (doc_exp, to_paise(doc_exp), claim_id),
                )
                if customer_corrections:
                    conn.execute(
                        "INSERT INTO claim_audits (claim_id, action, changed_fields, audit_note) VALUES (?, 'extraction_confirmed', ?, ?)",
                        (claim_id, json.dumps(customer_corrections), "Customer confirmed extracted claim data with corrections."),
                    )
                conn.commit()
            finally:
                conn.close()

        auto_analyze = str(form.get('auto_analyze', 'false')).lower() in ('1', 'true', 'yes')
        analysis_result = None
        if auto_analyze:
            analysis_result = controller.run_analysis(claim_id)

        created_claim = db.get_claim_by_id(claim_id)
        return success_response({
            'claim_id': claim_id,
            'claim_number': created_claim['claim_number'],
            'claim': created_claim,
            'documents_uploaded': len(uploaded_docs),
            'documents': uploaded_docs,
            'analysis': analysis_result,
            'message': f"Claim {created_claim['claim_number']} created successfully with {len(uploaded_docs)} document(s).",
        }, 201)
    except ValidationError as ve:
        return error_response(str(ve), 400, {'validation_errors': [str(ve)], 'field': ve.field})
    except Exception as e:
        logger.error(f"[API] create_claim error: {e}", exc_info=True)
        return error_response(f"Failed to create claim: {e}", 500)


@app.route('/api/claims/<int:claim_id>', methods=['GET'])
@auth.require_auth()
def get_claim(claim_id: int):
    claim = db.get_claim_by_id(claim_id)
    if not claim:
        msg = (
            f"Claim {claim_id} not found (hosted demo uses non-persistent /tmp storage that may reset across serverless instances)."
            if db.is_ephemeral_storage()
            else f"Claim {claim_id} not found"
        )
        return error_response(msg, 404)
    if not _user_owns_claim(g.current_user, claim):
        return error_response("Forbidden: You do not have access to this claim.", 403)
    return success_response({'claim': claim})


@app.route('/api/claims/<int:claim_id>/analyze', methods=['POST'])
@auth.require_auth()
def analyze_claim(claim_id: int):
    claim = db.get_claim_by_id(claim_id)
    if not claim:
        return error_response(f"Claim {claim_id} not found", 404)
    if not _user_owns_claim(g.current_user, claim):
        return error_response("Forbidden: You do not have permission to analyze this claim.", 403)
    if claim['status'] in ('approved', 'rejected', 'settled') and not claim.get('reopened'):
        return error_response(
            f"Claim is finalized with status '{claim['status']}'. Reopen the claim before re-running analysis.",
            400,
        )

    result = controller.run_analysis(claim_id)
    if not result.get('success'):
        return error_response(result.get('error', 'Analysis failed'), 400)

    return success_response({
        'claim_id': claim_id,
        'claim_number': result.get('claim_number'),
        'agents_run': result.get('agents_run', []),
        'agents_skipped': result.get('agents_skipped', []),
        'agents_failed': result.get('agents_failed', []),
        'execution_summary': result.get('execution_summary', {}),
        'new_status': result.get('new_status'),
        'risk_level': result.get('risk_level'),
        'coverage_outcome': result.get('coverage_outcome'),
        'estimated_payout': result.get('estimated_payout'),
        'recommendation': result.get('recommendation'),
        'agent_results': result.get('agent_results', {}),
        'errors': result.get('errors', []),
        'analysis_complete': result.get('analysis_complete', False),
        'analysis_version': result.get('analysis_version'),
        'model_version': result.get('model_version'),
        'message': f"7-Agent analysis complete. Recommendation: {result.get('recommendation', {}).get('decision', 'review').upper()}",
    })


@app.route('/api/claims/<int:claim_id>/review', methods=['POST'])
@auth.require_operator_access()
def review_claim(claim_id: int):
    claim = db.get_claim_by_id(claim_id)
    if not claim:
        return error_response(f"Claim {claim_id} not found", 404)

    if claim.get('settlement_status') == 'settled':
        return error_response("Claim has already been settled. Reopen and reverse settlement before modifying decision.", 409)

    data = request.get_json(silent=True) or {}
    decision = str(data.get('decision') or '').strip().lower()
    notes = str(data.get('notes') or '').strip()
    officer_name = str(data.get('officer_name') or g.current_user.get('full_name') or 'Claims Officer').strip()

    if decision == 'approved':
        decision = 'approve'
    elif decision == 'rejected':
        decision = 'reject'
    elif decision == 'under_review':
        decision = 'request_more_info'

    valid_decisions = ['approve', 'partial_approve', 'reject', 'escalate', 'request_more_info']
    if not decision or decision not in valid_decisions:
        return error_response(f"decision must be one of: {valid_decisions}", 400)

    approved_payout_float = None
    approved_payout_paise = None

    if decision in ('approve', 'partial_approve'):
        if claim['status'] == 'pending' or not claim.get('agent_results') or (claim.get('analysis_version') or 0) == 0:
            return error_response("Cannot approve a claim that has not been analyzed.", 400)
        if claim.get('is_outdated'):
            return error_response("Cannot approve a claim with outdated analysis. Re-run 7-agent analysis first.", 409)
        if not claim.get('analysis_complete'):
            return error_response("Cannot approve a claim whose last analysis had essential agent failures.", 409)

        pol_res = claim.get('agent_results', {}).get('policy', {})
        if not pol_res.get('policy_found') or not pol_res.get('is_covered') or claim.get('coverage_outcome') in ('NOT COVERED', 'NEEDS MORE INFORMATION'):
            return error_response(
                f"Cannot approve claim with coverage outcome '{claim.get('coverage_outcome')}' or unverified policy.",
                400,
            )

        policy_rec = db.get_policy(claim['policy_number'])
        if not policy_rec:
            return error_response(f"Policy '{claim['policy_number']}' not found in SQLite.", 400)
        if claim.get('policy_version_at_analysis') is not None and int(policy_rec['version']) != int(claim['policy_version_at_analysis']):
            return error_response("Policy configuration changed since last analysis. Re-run analysis before approval.", 409)

        calc_paise = int(claim.get('estimated_payout_paise') or to_paise(claim.get('estimated_payout') or 0))
        if data.get('approved_payout') not in (None, ''):
            try:
                app_dec = validate_non_negative_money(data['approved_payout'], 'approved_payout')
            except ValidationError as ve:
                return error_response(str(ve), 400)
            approved_payout_paise = to_paise(app_dec)
            if approved_payout_paise > calc_paise:
                return error_response(
                    f"Officer approved payout (₹{paise_to_float(approved_payout_paise):,.2f}) cannot exceed calculated maximum payable (₹{paise_to_float(calc_paise):,.2f}).",
                    400,
                )
        else:
            approved_payout_paise = calc_paise

        rem_paise = int(policy_rec.get('remaining_limit_paise') if policy_rec.get('remaining_limit_paise') is not None else to_paise(policy_rec['remaining_limit']))
        if approved_payout_paise > rem_paise:
            return error_response(
                f"Insufficient remaining policy balance (₹{paise_to_float(rem_paise):,.2f}) for approved payout (₹{paise_to_float(approved_payout_paise):,.2f}).",
                409,
            )
        approved_payout_float = paise_to_float(approved_payout_paise)

    # Save 'approve' as canonical officer_decision on partial_approve too so settle_claim accepts it cleanly while noting partial_approve in audit
    stored_decision = 'approve' if decision == 'partial_approve' else decision
    audit_notes = f"[Partial Approval] {notes}".strip() if decision == 'partial_approve' else notes

    db.save_human_review(
        claim_id,
        stored_decision,
        audit_notes,
        officer_name=officer_name,
        approved_payout=approved_payout_float,
        approved_payout_paise=approved_payout_paise,
    )

    status_map = {
        'approve': 'approved',
        'partial_approve': 'approved',
        'reject': 'rejected',
        'escalate': 'escalated',
        'request_more_info': 'pending_info',
    }
    new_status = status_map[decision]
    db.update_claim_status(claim_id, new_status)

    if stored_decision in ('approve', 'reject'):
        conn = db.get_connection()
        try:
            conn.execute("UPDATE claims SET reopened = 0 WHERE id = ?", (claim_id,))
            conn.commit()
        finally:
            conn.close()

    updated_claim = db.get_claim_by_id(claim_id)
    return success_response({
        'claim_id': claim_id,
        'decision': stored_decision,
        'raw_action': decision,
        'new_status': new_status,
        'approved_payout': approved_payout_float,
        'claim': updated_claim,
        'message': f"Review decision '{decision}' saved successfully by {officer_name}.",
    })


@app.route('/api/claims/<int:claim_id>/documents/<int:doc_id>/verify', methods=['POST'])
@auth.require_operator_access()
def verify_document_endpoint(claim_id: int, doc_id: int):
    data = request.get_json(silent=True) or {}
    status = str(data.get('status') or 'verified_by_officer').strip()
    if status not in ('verified_by_officer', 'content_unreadable', 'pending_human_verification'):
        return error_response("Invalid verification status.", 400)
    ok, payload = db.verify_document_by_officer(claim_id, doc_id, g.current_user['full_name'], status=status)
    if not ok:
        return error_response(payload.get('error', 'Failed'), 404)
    return success_response({**payload, 'claim': db.get_claim_by_id(claim_id)})


@app.route('/api/claims/<int:claim_id>/settle', methods=['POST'])
@auth.require_operator_access()
def settle_claim_endpoint(claim_id: int):
    data = request.get_json(silent=True) or {}
    ref = str(data.get('settlement_reference') or '').strip()
    approved_by = str(data.get('approved_by') or g.current_user.get('full_name') or 'Claims Officer').strip()
    notes = str(data.get('notes') or '').strip()

    ok, status_code, payload = db.settle_claim(
        claim_id=claim_id,
        settlement_reference=ref,
        approved_by=approved_by,
        notes=notes,
    )
    if not ok:
        return error_response(payload.get('error', 'Settlement failed'), status_code, payload)

    updated_claim = db.get_claim_by_id(claim_id)
    return success_response({**payload, 'claim': updated_claim})


@app.route('/api/claims/<int:claim_id>/reverse-settlement', methods=['POST'])
@auth.require_operator_access()
def reverse_settlement_endpoint(claim_id: int):
    data = request.get_json(silent=True) or {}
    ref = str(data.get('settlement_reference') or '').strip()
    reason = str(data.get('reason') or '').strip()
    officer = str(data.get('officer_name') or g.current_user.get('full_name') or 'Claims Officer').strip()
    if not ref:
        return error_response("settlement_reference is required.", 400)

    ok, status_code, payload = db.reverse_settlement(claim_id, ref, reason, officer_name=officer)
    if not ok:
        return error_response(payload.get('error', 'Reversal failed'), status_code, payload)
    return success_response({**payload, 'claim': db.get_claim_by_id(claim_id)})


@app.route('/api/claims/<int:claim_id>', methods=['PUT'])
@auth.require_operator_access(allow_owner_in_strict=True)
def update_claim(claim_id: int):
    claim = db.get_claim_by_id(claim_id)
    if not claim:
        return error_response(f"Claim {claim_id} not found", 404)
    if not _user_owns_claim(g.current_user, claim):
        return error_response("Forbidden: You do not have permission to edit this claim.", 403)

    if claim.get('status') in ('approved', 'rejected', 'settled') and not claim.get('reopened'):
        return error_response(
            f"Claim is finalized with status '{claim.get('status')}'. Use the controlled Reopen Claim process before editing.",
            400,
        )

    data = dict(request.get_json(silent=True) or {})
    # Never let customers/callers set status or authoritative payouts via PUT
    for forbidden in ('status', 'approved_payout', 'estimated_payout', 'settled_payout', 'coverage_outcome'):
        data.pop(forbidden, None)

    audit_note = str(data.pop('audit_note', None) or f"Claim details updated by {g.current_user['username']}")

    if 'insurance_type' in data and data['insurance_type'] and data['insurance_type'] not in INSURANCE_TYPES:
        return error_response(f"insurance_type must be one of: {INSURANCE_TYPES}", 400)

    try:
        ok, info = db.update_claim(claim_id, data, audit_note=audit_note)
        if not ok:
            return error_response(info.get('error', 'Update failed'), 400)
        updated_claim = db.get_claim_by_id(claim_id)
        return success_response({
            'claim': updated_claim,
            'is_outdated': updated_claim['is_outdated'],
            'changed_fields': info.get('changed_fields', {}),
            'message': info.get('message', 'Claim updated. Re-analysis required.'),
        })
    except ValidationError as ve:
        return error_response(str(ve), 400, {'field': ve.field})
    except Exception as e:
        logger.error(f"[API] update_claim error: {e}", exc_info=True)
        return error_response(f"Failed to update claim: {e}", 500)


@app.route('/api/claims/<int:claim_id>/documents', methods=['POST'])
@auth.require_operator_access(allow_owner_in_strict=True)
def add_claim_document(claim_id: int):
    claim = db.get_claim_by_id(claim_id)
    if not claim:
        return error_response(f"Claim {claim_id} not found", 404)
    if not _user_owns_claim(g.current_user, claim):
        return error_response("Forbidden: You do not have permission to upload documents to this claim.", 403)

    if claim.get('status') in ('approved', 'rejected', 'settled') and not claim.get('reopened'):
        return error_response(
            f"Claim is finalized with status '{claim.get('status')}'. Reopen claim before modifying documents.",
            400,
        )

    if 'files' not in request.files and 'file' not in request.files and 'documents' not in request.files:
        return error_response("No file uploaded", 400)

    files = request.files.getlist('files') or request.files.getlist('documents') or ([request.files['file']] if 'file' in request.files else [])
    doc_type = request.form.get('doc_type', 'Supporting Document')
    doc_types_raw = request.form.getlist('doc_types')
    uploaded = []

    for idx, f in enumerate(files):
        if not f or not f.filename or not allowed_file(f.filename):
            continue
        dt = doc_types_raw[idx] if idx < len(doc_types_raw) and doc_types_raw[idx] else doc_type
        doc_sum, _ = _save_uploaded_file(claim_id, f, doc_type=dt)
        uploaded.append(doc_sum)

    if not uploaded:
        return error_response("No valid files uploaded (allowed: pdf, jpg, jpeg, png, gif, webp).", 400)

    conn = db.get_connection()
    try:
        cursor = conn.cursor()
        db._archive_analysis_history(cursor, claim_id, is_stale=1)
        cursor.execute("UPDATE claims SET is_outdated = 1, updated_at = datetime('now') WHERE id = ?", (claim_id,))
        cursor.execute(
            "INSERT INTO claim_audits (claim_id, action, changed_fields, audit_note) VALUES (?, ?, ?, ?)",
            (claim_id, 'DOCUMENT_UPLOAD', json.dumps({'uploaded_files': uploaded}), f"Uploaded {len(uploaded)} document(s)"),
        )
        conn.commit()
    finally:
        conn.close()

    return success_response({
        'uploaded': uploaded,
        'claim': db.get_claim_by_id(claim_id),
        'message': f"Successfully uploaded {len(uploaded)} document(s). Re-analysis required.",
    }, 201)


@app.route('/api/claims/<int:claim_id>/documents/<int:doc_id>', methods=['DELETE'])
@auth.require_operator_access(allow_owner_in_strict=True)
def remove_claim_document(claim_id: int, doc_id: int):
    claim = db.get_claim_by_id(claim_id)
    if not claim:
        return error_response(f"Claim {claim_id} not found", 404)
    if not _user_owns_claim(g.current_user, claim):
        return error_response("Forbidden: You do not have permission to delete documents from this claim.", 403)

    ok, msg = db.delete_document(claim_id, doc_id)
    if not ok:
        status_code = 400 if 'finalized' in msg.lower() else 404
        return error_response(msg or f"Document {doc_id} not found", status_code)

    return success_response({
        'deleted_doc_id': doc_id,
        'claim': db.get_claim_by_id(claim_id),
        'message': msg,
    })


@app.route('/api/claims/<int:claim_id>/reopen', methods=['POST'])
@auth.require_operator_access()
def reopen_claim_endpoint(claim_id: int):
    claim = db.get_claim_by_id(claim_id)
    if not claim:
        return error_response(f"Claim {claim_id} not found", 404)

    data = request.get_json(silent=True) or {}
    reason = str(data.get('reason') or '').strip()
    if len(reason) < 5:
        return error_response("An amendment reason of at least 5 characters is required to reopen this claim.", 400)

    ok, info = db.reopen_claim(claim_id, reason)
    if not ok:
        return error_response(info.get('error', 'Failed to reopen claim'), 400)

    return success_response({
        'claim': db.get_claim_by_id(claim_id),
        'settlement_status': info.get('settlement_status'),
        'message': info.get('message', f"Claim reopened for reason: '{reason}'."),
    })


@app.route('/api/claims/<int:claim_id>/audits', methods=['GET'])
@auth.require_auth()
def get_claim_audits_endpoint(claim_id: int):
    claim = db.get_claim_by_id(claim_id)
    if not claim:
        return error_response(f"Claim {claim_id} not found", 404)
    if not _user_owns_claim(g.current_user, claim):
        return error_response("Forbidden", 403)
    return success_response({'audits': db.get_claim_audits(claim_id)})


@app.route('/api/claims/<int:claim_id>/history', methods=['GET'])
@auth.require_auth()
def get_analysis_history_endpoint(claim_id: int):
    claim = db.get_claim_by_id(claim_id)
    if not claim:
        return error_response(f"Claim {claim_id} not found", 404)
    if not _user_owns_claim(g.current_user, claim):
        return error_response("Forbidden", 403)
    return success_response({'history': db.get_analysis_history(claim_id)})


@app.route('/api/dashboard/stats', methods=['GET'])
@auth.require_auth()
def dashboard_stats():
    try:
        user = g.current_user
        if user['role'] == 'officer':
            stats = db.get_dashboard_stats()
        else:
            all_claims = db.get_all_claims()
            my_claims = [c for c in all_claims if _user_owns_claim(user, c)]
            my_policies = db.get_policies_for_user(user)
            by_status = {}
            by_type = {}
            for c in my_claims:
                by_status[c['status']] = by_status.get(c['status'], 0) + 1
                by_type[c['insurance_type']] = by_type.get(c['insurance_type'], 0) + 1
            stats = {
                'total_claims': len(my_claims),
                'pending_claims': sum(1 for c in my_claims if c['status'] in ('pending', 'pending_info', 'under_review', 'analyzed')),
                'requiring_review': sum(1 for c in my_claims if c['status'] in ('analyzed', 'flagged', 'under_review')),
                'completed_reviews': sum(1 for c in my_claims if c['status'] in ('approved', 'rejected', 'settled')),
                'high_risk_claims': sum(1 for c in my_claims if c.get('risk_level') == 'high'),
                'total_claimed_amount': round(sum(float(c.get('claimed_amount') or 0) for c in my_claims), 2),
                'total_settled_amount': round(sum(float(c.get('settled_payout') or 0) for c in my_claims), 2),
                'assigned_policies_count': len(my_policies),
                'by_insurance_type': by_type,
                'by_status': by_status,
            }

        gemini_info = gemini_service.get_status()
        ml_info = get_ml_status()
        by_st = stats.get('by_status') or {}
        stats['approved_claims'] = by_st.get('approved', 0) + by_st.get('settled', 0)
        stats['rejected_claims'] = by_st.get('rejected', 0)
        stats['local_demo_mode'] = auth.is_local_demo_mode()
        stats['role'] = user['role']
        stats['ml_ready'] = ml_info['ml_ready']
        stats['ml_status'] = ml_info
        stats['ocr_status'] = get_ocr_status()
        stats['gemini_mode'] = 'ai-assisted' if gemini_info['available'] else 'offline-local-mode'
        stats['gemini_status'] = gemini_info['status']
        stats['gemini_status_label'] = gemini_info['status_label']
        stats['gemini_status_detail'] = gemini_info['status_detail']
        stats['gemini_model'] = gemini_info['model']
        stats['agent_count'] = controller.get_registered_agents_count()
        stats['registered_agents'] = controller.get_registered_agents_info()
        return success_response(stats)
    except Exception as e:
        return error_response(f"Failed to fetch stats: {e}", 500)


@app.route('/api/uploads/<filename>', methods=['GET'])
@auth.require_operator_access(allow_owner_in_strict=True)
def get_upload(filename: str):
    return send_from_directory(UPLOAD_FOLDER, filename)


@app.route('/api/database/info', methods=['GET'])
@auth.require_operator_access()
def database_info():
    try:
        return success_response(db.get_database_info())
    except Exception as e:
        return error_response(f"Failed to fetch database information: {e}", 500)


@app.route('/api/database/table/<table_name>', methods=['GET'])
@auth.require_operator_access()
def database_table(table_name: str):
    try:
        limit = min(int(request.args.get('limit', 50)), 100)
        offset = max(int(request.args.get('offset', 0)), 0)
        data = db.get_table_data(table_name, limit, offset)
        if 'error' in data:
            return error_response(data['error'], 400)
        return success_response(data)
    except Exception as e:
        return error_response(f"Failed to fetch table records: {e}", 500)


@app.errorhandler(404)
def not_found(e):
    return error_response("Endpoint not found", 404)


@app.errorhandler(413)
def file_too_large(e):
    mb = round(app.config['MAX_CONTENT_LENGTH'] / (1024 * 1024), 1)
    return error_response(f"Uploaded payload too large. Maximum allowed size is {mb} MB.", 413)


@app.errorhandler(500)
def internal_error(e):
    logger.error(f"[Flask] Internal error: {e}")
    return error_response("Internal server error", 500)


if __name__ == '__main__':
    reload_models()
    ml_st = get_ml_status()
    ocr_st = get_ocr_status()
    logger.info("=" * 64)
    logger.info("  InsurAI — Multi-Agent AI Insurance Claim Assistant (v2.1)")
    logger.info("=" * 64)
    logger.info(f"  Local ML Classifier: {ml_st['status_label']} ({ml_st['algorithm']})")
    logger.info(f"  PDF / OCR Engine: PyMuPDF={ocr_st['pymupdf_available']} | Tesseract={ocr_st['tesseract_binary_found']}")
    logger.info(f"  Financial & Rules Engine: READY (Decimal/Paise)")
    logger.info(f"  Gemini Optional Narrative: {'ENABLED' if gemini_service.is_available() else 'DISABLED (100% local mode)'}")
    logger.info(f"  Database: {db.get_db_path()}")
    logger.info("  Listening on http://127.0.0.1:5000 (local demonstration mode)")
    logger.info("=" * 64)
    app.run(debug=False, port=5000, host='127.0.0.1', use_reloader=False)
