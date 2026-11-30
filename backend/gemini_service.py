"""
Gemini AI Service Module (Optional Narrative Enhancement).
Wraps google-genai with graceful fallback. Core InsurAI classification,
policy verification, mathematical calculation, and assessment run 100%
independently when Gemini is disabled or unavailable.
"""

import os
import logging
from pathlib import Path
from dotenv import load_dotenv

env_path = Path(__file__).resolve().parent / '.env'
if env_path.exists():
    load_dotenv(dotenv_path=env_path)
else:
    load_dotenv()

logger = logging.getLogger(__name__)

_client = None
_model_name = os.environ.get('GEMINI_MODEL', 'gemini-2.5-flash').strip() or 'gemini-2.5-flash'
_gemini_available = False
_quota_exhausted = False
_status = 'missing_key'
_status_label = 'Disabled / Missing Key'
_status_detail = 'Optional Gemini narrative service not configured. Core ML & deterministic rules active.'


def _is_explicitly_disabled() -> bool:
    val = os.environ.get('INSURAI_DISABLE_GEMINI', '').strip().lower()
    return val in ('1', 'true', 'yes', 'on')


def categorize_gemini_error(e: Exception) -> tuple[str, str]:
    """Classify Gemini API errors without ever exposing raw API keys."""
    try:
        from google.genai import errors
    except ImportError:
        errors = None

    err_str = str(e).lower()
    if (errors and isinstance(e, errors.ClientError) and e.code in (401, 403)) or \
       'api_key_invalid' in err_str or 'permission_denied' in err_str or 'unauthenticated' in err_str:
        return 'authentication_error', f"Authentication Error ({getattr(e, 'code', '401/403')}): Invalid API key or permission denied."
    if (errors and isinstance(e, errors.ClientError) and e.code == 429) or \
       'resource_exhausted' in err_str or 'quota' in err_str or 'rate limit' in err_str:
        return 'quota_error', "Quota Exhausted (429): Free-tier limit reached."
    if (errors and isinstance(e, errors.ClientError) and e.code == 404) or \
       'not_found' in err_str or 'not supported' in err_str:
        return 'model_error', f"Model Error (404): Model '{_model_name}' not found."
    if (errors and isinstance(e, errors.ServerError)) or '503' in err_str or 'unavailable' in err_str:
        return 'server_error', f"Server Error: Model '{_model_name}' temporarily unavailable."
    import socket
    if any(ind in err_str for ind in ('network', 'connection', 'timeout', 'getaddrinfo')) or isinstance(e, (TimeoutError, ConnectionError, socket.error)):
        return 'network_error', f"Network Error: Unable to connect to Gemini API ({type(e).__name__})."
    return 'api_error', f"API Error ({type(e).__name__}): {str(e)[:120]}"


def init_gemini():
    """Initialize Gemini client if enabled and key is set. Never makes startup API calls."""
    global _client, _model_name, _gemini_available, _status, _status_label, _status_detail

    if env_path.exists():
        load_dotenv(dotenv_path=env_path, override=False)

    if _is_explicitly_disabled():
        _client = None
        _gemini_available = False
        _status = 'disabled'
        _status_label = 'Disabled (Offline Mode)'
        _status_detail = 'Gemini explicitly disabled via INSURAI_DISABLE_GEMINI. Core workflow running locally.'
        return

    _model_name = os.environ.get('GEMINI_MODEL', 'gemini-2.5-flash').strip() or 'gemini-2.5-flash'
    api_key = os.environ.get('GEMINI_API_KEY', '').strip()

    if not api_key or api_key == 'your_gemini_api_key_here':
        _client = None
        _gemini_available = False
        _status = 'missing_key'
        _status_label = 'Optional / Not Configured'
        _status_detail = 'No GEMINI_API_KEY set. Core ML + deterministic calculation engine active.'
        return

    if _quota_exhausted:
        _gemini_available = False
        _status = 'quota_exhausted'
        _status_label = 'Quota Exhausted'
        _status_detail = 'Daily quota exhausted for session. Deterministic narrative active.'
        return

    try:
        from google import genai
        from google.genai import types

        _client = genai.Client(
            api_key=api_key,
            http_options=types.HttpOptions(
                timeout=12000,
                retry_options=types.HttpRetryOptions(attempts=1, http_status_codes=[503])
            )
        )
        _gemini_available = True
        _status = 'connected'
        _status_label = 'Optional AI Ready'
        _status_detail = f"Optional Gemini client initialized ({_model_name}); startup test skipped."
    except ImportError:
        _client = None
        _gemini_available = False
        _status = 'sdk_missing'
        _status_label = 'SDK Not Installed'
        _status_detail = 'google-genai SDK not installed. Core workflow running locally.'
    except Exception as e:
        _, err_msg = categorize_gemini_error(e)
        _client = None
        _gemini_available = False
        _status = 'connection_error'
        _status_label = 'Unavailable'
        _status_detail = err_msg


def test_connection() -> dict:
    """Explicitly test Gemini connectivity only on user request."""
    global _client, _gemini_available, _quota_exhausted, _status, _status_label, _status_detail
    if _is_explicitly_disabled():
        return {'success': False, 'status': 'disabled', 'status_label': 'Disabled (Offline Mode)', 'message': _status_detail, 'model': _model_name}
    if not _client:
        init_gemini()
        if not _client:
            return {'success': False, 'status': _status, 'status_label': _status_label, 'message': _status_detail, 'model': _model_name}
    if _quota_exhausted:
        return {'success': False, 'status': 'quota_exhausted', 'status_label': 'Quota Exhausted', 'message': _status_detail, 'model': _model_name}

    try:
        res = _client.models.generate_content(model=_model_name, contents="Reply with: OK")
        if res and res.text:
            _gemini_available = True
            _status = 'connected'
            _status_label = 'Optional AI Ready'
            _status_detail = f"Connected to '{_model_name}'."
            return {'success': True, 'status': 'connected', 'status_label': 'Connected', 'message': _status_detail, 'model': _model_name, 'response': res.text.strip()}
        return {'success': False, 'status': 'connection_error', 'status_label': 'Connection Error', 'message': 'Empty response', 'model': _model_name}
    except Exception as e:
        err_type, err_msg = categorize_gemini_error(e)
        if err_type == 'quota_error':
            _quota_exhausted = True
            _status = 'quota_exhausted'
            _status_label = 'Quota Exhausted'
        else:
            _status = 'connection_error'
            _status_label = 'Connection Error'
        _gemini_available = False
        _status_detail = err_msg
        return {'success': False, 'status': _status, 'status_label': _status_label, 'message': err_msg, 'model': _model_name}


def is_available() -> bool:
    return (not _is_explicitly_disabled()) and _gemini_available and not _quota_exhausted and (_client is not None)


def get_model_name() -> str:
    return _model_name


def get_status() -> dict:
    if _is_explicitly_disabled():
        return {
            'available': False,
            'status': 'disabled',
            'status_label': 'Disabled (Offline Mode)',
            'status_detail': 'Gemini disabled via INSURAI_DISABLE_GEMINI. All core workflows operate locally.',
            'model': _model_name,
            'quota_exhausted': False,
            'optional': True,
        }
    effective_status = 'quota_exhausted' if _quota_exhausted else _status
    effective_label = 'Quota Exhausted' if _quota_exhausted else _status_label
    return {
        'available': is_available(),
        'status': effective_status,
        'status_label': effective_label,
        'status_detail': _status_detail,
        'model': _model_name,
        'quota_exhausted': _quota_exhausted,
        'optional': True,
    }


def classify_claim_category(description: str, insurance_type: str) -> dict:
    """Legacy signature kept for compatibility; primary classification uses local ML model."""
    return {
        'category': _rule_based_category(insurance_type),
        'reasoning': 'Primary classification is handled by local ML classifier.',
        'ai_used': False,
    }


def summarize_claim_assessment(claim_data: dict, agent_outputs: dict) -> dict:
    """
    Generate optional narrative summary via Gemini if available; otherwise return
    deterministic structured summary. Never alters financial numbers or decisions.
    """
    global _quota_exhausted, _gemini_available, _status, _status_label, _status_detail

    deterministic = _rule_based_summary(claim_data, agent_outputs)
    if not is_available():
        return {'summary': deterministic, 'ai_used': False}

    policy = agent_outputs.get('policy', {})
    doc = agent_outputs.get('document', {})
    anomaly = agent_outputs.get('anomaly', {})
    billing = agent_outputs.get('billing', {})

    prompt = (
        "Write a concise, neutral 2-sentence insurance claim assessment summary from these verified facts. "
        "Do NOT alter numbers or override the recommendation.\n"
        f"Claimant: {claim_data.get('customer_name')}, Type: {claim_data.get('insurance_type')} / {claim_data.get('claim_category')}\n"
        f"Claimed: ₹{float(claim_data.get('claimed_amount') or 0):,.2f}, Calculated Payout: ₹{float(billing.get('estimated_payout') or 0):,.2f}\n"
        f"Policy Outcome: {policy.get('coverage_outcome')}, Document Status: {doc.get('overall_status')}\n"
        f"Anomaly Risk: {anomaly.get('risk_level')}, System Recommendation: {agent_outputs.get('decision')}"
    )
    try:
        res = _client.models.generate_content(model=_model_name, contents=prompt)
        text = (res.text or '').strip()
        if len(text) > 20:
            return {'summary': text, 'ai_used': True}
        return {'summary': deterministic, 'ai_used': False}
    except Exception as e:
        err_type, err_msg = categorize_gemini_error(e)
        if err_type == 'quota_error':
            _quota_exhausted = True
            _gemini_available = False
            _status = 'quota_exhausted'
            _status_label = 'Quota Exhausted'
            _status_detail = err_msg
        logger.warning(f"[Gemini] Narrative fallback ({err_type}): {err_msg}")
        return {'summary': deterministic, 'ai_used': False}


def _rule_based_category(insurance_type: str) -> str:
    defaults = {'Health': 'Hospitalization', 'Motor': 'Accident', 'Travel': 'Trip Cancellation', 'Property': 'Fire Damage'}
    return defaults.get(insurance_type, 'General')


def _rule_based_summary(claim_data: dict, agent_outputs: dict) -> str:
    name = claim_data.get('customer_name', 'Claimant')
    ins_type = claim_data.get('insurance_type', 'Insurance')
    cat = claim_data.get('claim_category', 'General')
    amount = float(claim_data.get('claimed_amount') or 0)
    policy = agent_outputs.get('policy', {})
    cov_outcome = policy.get('coverage_outcome', 'NEEDS MORE INFORMATION')
    doc_status = agent_outputs.get('document', {}).get('overall_status', 'unknown')
    anomaly_count = len(agent_outputs.get('anomaly', {}).get('flags', []))
    payout = float(agent_outputs.get('billing', {}).get('estimated_payout') or 0)
    decision = str(agent_outputs.get('decision', 'review')).upper()

    return (
        f"Claim for {name} ({ins_type} / {cat}) claiming ₹{amount:,.2f} was evaluated locally. "
        f"Policy coverage outcome: {cov_outcome}; document verification: {doc_status}; "
        f"calculated estimated payout: ₹{payout:,.2f}; anomaly indicators: {anomaly_count}. "
        f"System recommendation: {decision} (generated deterministically without external LLM)."
    )
