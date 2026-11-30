"""
Lightweight Role-Based Authentication & Authorization for InsurAI Educational Demo.

- Stores user credentials with Werkzeug salted password hashes (PBKDF2-SHA256 / scrypt).
- Issues HMAC-SHA256 signed bearer tokens with expiration.
- Enforces Customer vs Officer authorization on backend API routes.
- Clearly labelled as a local educational demonstration auth layer (not production IAM).
"""

import base64
import hashlib
import hmac
import json
import logging
import os
import secrets
import time
from functools import wraps

from flask import current_app, g, request
from werkzeug.security import check_password_hash, generate_password_hash

logger = logging.getLogger(__name__)

TOKEN_TTL_SECONDS = 60 * 60 * 12  # 12 hours

LOCALHOST_HOSTS = {'127.0.0.1', '::1', 'localhost'}


def is_local_demo_mode() -> bool:
    """
    Return True ONLY when running in explicitly permitted localhost-only demonstration mode.
    Disabled automatically if INSURAI_REQUIRE_AUTH=1, INSURAI_PRODUCTION=1, FLASK_ENV=production,
    app.config['ENFORCE_AUTH']=True, or when a request arrives from a non-localhost host.
    """
    if os.environ.get('INSURAI_PRODUCTION', '').strip() == '1':
        return False
    if os.environ.get('FLASK_ENV', '').strip().lower() == 'production':
        return False
    if os.environ.get('INSURAI_REQUIRE_AUTH', '').strip() == '1':
        return False
    if os.environ.get('INSURAI_LOCAL_DEMO_MODE', '1').strip() == '0':
        return False
    try:
        if current_app and current_app.config.get('ENFORCE_AUTH'):
            return False
        host_only = (request.host or '').split(':')[0].lower()
        remote = (request.remote_addr or '127.0.0.1').lower()
        if host_only and host_only not in LOCALHOST_HOSTS:
            return False
        if remote and remote not in LOCALHOST_HOSTS:
            return False
    except RuntimeError:
        pass
    return True


def _local_demo_operator() -> dict:
    return {
        'id': 0,
        'username': 'local_demo_operator',
        'full_name': 'Local Demo Operator',
        'email': '',
        'role': 'officer',
        'is_active': 1,
        'is_local_demo': True,
    }


def _get_signing_secret() -> bytes:
    """Retrieve or lazily create a local HMAC signing secret persisted in SQLite app_settings."""
    env_secret = os.environ.get('INSURAI_AUTH_SECRET', '').strip()
    if env_secret:
        return env_secret.encode('utf-8')

    import database as db
    conn = db.get_connection()
    try:
        conn.execute(
            "CREATE TABLE IF NOT EXISTS app_settings (key TEXT PRIMARY KEY, value TEXT NOT NULL)"
        )
        row = conn.execute("SELECT value FROM app_settings WHERE key = 'auth_secret'").fetchone()
        if row:
            return row['value'].encode('utf-8')
        new_secret = secrets.token_hex(32)
        conn.execute("INSERT OR IGNORE INTO app_settings (key, value) VALUES ('auth_secret', ?)", (new_secret,))
        conn.commit()
        row2 = conn.execute("SELECT value FROM app_settings WHERE key = 'auth_secret'").fetchone()
        return (row2['value'] if row2 else new_secret).encode('utf-8')
    finally:
        conn.close()


def hash_password(plain_password: str) -> str:
    return generate_password_hash(plain_password)


def verify_password(plain_password: str, password_hash: str) -> bool:
    if not plain_password or not password_hash:
        return False
    return check_password_hash(password_hash, plain_password)


def issue_token(user: dict) -> str:
    payload = {
        'uid': int(user['id']),
        'username': user['username'],
        'role': user['role'],
        'full_name': user['full_name'],
        'exp': int(time.time()) + TOKEN_TTL_SECONDS,
    }
    payload_b64 = base64.urlsafe_b64encode(json.dumps(payload, separators=(',', ':')).encode('utf-8')).decode('ascii').rstrip('=')
    sig = hmac.new(_get_signing_secret(), payload_b64.encode('ascii'), hashlib.sha256).hexdigest()
    return f"{payload_b64}.{sig}"


def decode_token(token: str) -> dict | None:
    if not token or '.' not in token:
        return None
    try:
        payload_b64, sig = token.split('.', 1)
        expected = hmac.new(_get_signing_secret(), payload_b64.encode('ascii'), hashlib.sha256).hexdigest()
        if not hmac.compare_digest(sig, expected):
            return None
        padded = payload_b64 + '=' * (-len(payload_b64) % 4)
        payload = json.loads(base64.urlsafe_b64decode(padded.encode('ascii')).decode('utf-8'))
        if int(payload.get('exp', 0)) < int(time.time()):
            return None
        return payload
    except Exception:
        return None


def get_current_user() -> dict | None:
    """
    Resolve authenticated user from Authorization Bearer header.
    If no Bearer token is provided and localhost-only demo mode is enabled,
    returns the explicitly labelled Local Demo Operator context.
    """
    auth_header = request.headers.get('Authorization', '').strip()
    if not auth_header.lower().startswith('bearer '):
        if is_local_demo_mode():
            return _local_demo_operator()
        return None
    token = auth_header[7:].strip()
    payload = decode_token(token)
    if not payload:
        return None

    import database as db
    user = db.get_user_by_id(payload['uid'])
    if not user or not user.get('is_active', 1):
        return None
    return user


def require_auth(roles: tuple[str, ...] | list[str] | None = None):
    """Decorator enforcing valid authentication and optional role membership."""
    def decorator(fn):
        @wraps(fn)
        def wrapper(*args, **kwargs):
            from flask import jsonify
            user = get_current_user()
            if not user:
                return jsonify({'success': False, 'error': 'Authentication required. Please sign in.'}), 401
            if roles and user.get('role') not in roles:
                return jsonify({
                    'success': False,
                    'error': f"Forbidden: '{user.get('role')}' role cannot perform this action. Required role: {', '.join(roles)}.",
                }), 403
            g.current_user = user
            return fn(*args, **kwargs)
        return wrapper
    return decorator
