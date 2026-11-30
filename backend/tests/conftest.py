"""
Shared pytest fixtures providing isolated temporary SQLite databases and Flask test clients.
Never touches the production backend/insurance_claims.db.
"""

import os
import sys
from pathlib import Path
import pytest

BACKEND_DIR = Path(__file__).resolve().parent.parent
if str(BACKEND_DIR) not in sys.path:
    sys.path.insert(0, str(BACKEND_DIR))


def make_test_pdf_bytes(text: str = "Test Document") -> bytes:
    """Create a minimal valid single-page PDF 1.4 with extractable text using zero external deps."""
    safe_text = text.replace("\\", "\\\\").replace("(", "\\(").replace(")", "\\)")
    stream = f"BT /F1 12 Tf 72 720 Td ({safe_text}) Tj ET".encode("latin-1", errors="replace")
    objs = [
        b"1 0 obj\n<< /Type /Catalog /Pages 2 0 R >>\nendobj\n",
        b"2 0 obj\n<< /Type /Pages /Kids [3 0 R] /Count 1 >>\nendobj\n",
        b"3 0 obj\n<< /Type /Page /Parent 2 0 R /MediaBox [0 0 612 792] /Contents 4 0 R /Resources << /Font << /F1 5 0 R >> >> >>\nendobj\n",
        b"4 0 obj\n<< /Length " + str(len(stream)).encode("ascii") + b" >>\nstream\n" + stream + b"\nendstream\nendobj\n",
        b"5 0 obj\n<< /Type /Font /Subtype /Type1 /BaseFont /Helvetica >>\nendobj\n",
    ]
    header = b"%PDF-1.4\n"
    offsets = []
    body = bytearray()
    pos = len(header)
    for obj in objs:
        offsets.append(pos)
        body.extend(obj)
        pos += len(obj)
    xref_pos = pos
    xref = [f"xref\n0 {len(objs) + 1}\n0000000000 65535 f \n".encode("ascii")]
    for off in offsets:
        xref.append(f"{off:010d} 00000 n \n".encode("ascii"))
    trailer = (
        f"trailer\n<< /Size {len(objs) + 1} /Root 1 0 R >>\nstartxref\n{xref_pos}\n%%EOF\n"
    ).encode("ascii")
    return header + bytes(body) + b"".join(xref) + trailer


@pytest.fixture()
def isolated_db(tmp_path, monkeypatch):
    """Create a fresh isolated temporary SQLite database for each test."""
    db_file = tmp_path / "test_insurai.db"
    upload_dir = tmp_path / "uploads"
    upload_dir.mkdir(parents=True, exist_ok=True)
    monkeypatch.setenv("INSURAI_DB_PATH", str(db_file))
    monkeypatch.setenv("INSURAI_DISABLE_GEMINI", "1")

    import database as db
    monkeypatch.setattr(db, "DB_PATH", str(db_file))
    db.init_db()

    import gemini_service
    gemini_service.init_gemini()
    return db


@pytest.fixture()
def client(isolated_db, tmp_path, monkeypatch):
    """Flask test client wired to isolated temporary DB and offline Gemini mode."""
    import app as flask_app
    upload_dir = tmp_path / "uploads"
    upload_dir.mkdir(parents=True, exist_ok=True)
    monkeypatch.setattr(flask_app, "UPLOAD_FOLDER", str(upload_dir))
    flask_app.app.config["UPLOAD_FOLDER"] = str(upload_dir)
    flask_app.app.config["TESTING"] = True
    return flask_app.app.test_client()


def login_headers(client, username: str, password: str) -> dict:
    """Authenticate a demo user and return Authorization header dict."""
    resp = client.post("/api/auth/login", json={"username": username, "password": password})
    assert resp.status_code == 200, resp.get_json()
    token = resp.get_json()["data"]["token"]
    return {"Authorization": f"Bearer {token}"}


@pytest.fixture()
def customer_headers(client):
    return login_headers(client, "customer", "Customer@2026")


@pytest.fixture()
def ananya_headers(client):
    return login_headers(client, "ananya", "Customer@2026")


@pytest.fixture()
def officer_headers(client):
    return login_headers(client, "officer", "Officer@2026")

