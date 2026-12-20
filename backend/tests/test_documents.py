import io
import os

import pytest

from app.core.security import hash_password
from app.models.user import User, UserRole


def make_admin_token(client, db_session):
    admin = User(name="Admin", email="admin2@test.com", password_hash=hash_password("AdminPass123!"), role=UserRole.ADMIN)
    db_session.add(admin)
    db_session.commit()
    return client.post(
        "/api/auth/login", json={"email": "admin2@test.com", "password": "AdminPass123!"}
    ).json()["access_token"]


def make_student_token(client):
    client.post("/api/auth/register", json={"name": "Student", "email": "stud2@test.com", "password": "Password123!"})
    return client.post(
        "/api/auth/login", json={"email": "stud2@test.com", "password": "Password123!"}
    ).json()["access_token"]


def test_unsupported_file_rejected(client, db_session):
    token = make_admin_token(client, db_session)
    files = {"file": ("notes.txt", io.BytesIO(b"just text"), "text/plain")}
    data = {"title": "Notes", "category": "GENERAL"}
    response = client.post("/api/documents", files=files, data=data, headers={"Authorization": f"Bearer {token}"})
    assert response.status_code == 400


def test_mismatched_extension_and_mime_rejected(client, db_session):
    token = make_admin_token(client, db_session)
    files = {"file": ("notice.jpg", io.BytesIO(b"not-a-pdf"), "application/pdf")}
    data = {"title": "Mismatch", "category": "GENERAL"}
    response = client.post("/api/documents", files=files, data=data, headers={"Authorization": f"Bearer {token}"})
    assert response.status_code == 400


def test_empty_pdf_rejected(client, db_session):
    token = make_admin_token(client, db_session)
    files = {"file": ("empty.pdf", io.BytesIO(b""), "application/pdf")}
    data = {"title": "Empty", "category": "GENERAL"}
    response = client.post("/api/documents", files=files, data=data, headers={"Authorization": f"Bearer {token}"})
    assert response.status_code == 400


def test_invalid_category_rejected(client, db_session):
    token = make_admin_token(client, db_session)
    files = {"file": ("rules.pdf", io.BytesIO(b"%PDF-1.4 fake"), "application/pdf")}
    data = {"title": "Rules", "category": "NOT_A_REAL_CATEGORY"}
    response = client.post("/api/documents", files=files, data=data, headers={"Authorization": f"Bearer {token}"})
    assert response.status_code == 422


@pytest.mark.parametrize(
    ("filename", "payload", "upload_mime", "expected_media_type"),
    [
        ("notice.jpg", b"\xff\xd8\xff\xe0fake-jpg", "image/jpeg", "image/jpeg"),
        ("notice.jpeg", b"\xff\xd8\xff\xe0fake-jpeg", "image/jpeg", "image/jpeg"),
        ("scan.png", b"\x89PNG\r\n\x1a\nfake-png", "image/png", "image/png"),
        ("circular.webp", b"RIFF0000WEBP", "image/webp", "image/webp"),
        ("board.bmp", b"BMfake-bmp", "image/bmp", "image/bmp"),
        ("multipage.tiff", b"II*\x00fake-tiff", "image/tiff", "image/tiff"),
    ],
)
def test_image_uploads_accepted_and_served_with_correct_media_type(
    client, db_session, tmp_path, monkeypatch, filename, payload, upload_mime, expected_media_type
):
    from app.core.config import settings
    from app.models.document import Document

    monkeypatch.setattr(settings, "UPLOAD_DIR", str(tmp_path))
    token = make_admin_token(client, db_session)
    files = {"file": (filename, io.BytesIO(payload), upload_mime)}
    data = {"title": f"Upload {filename}", "category": "GENERAL"}
    response = client.post("/api/documents", files=files, data=data, headers={"Authorization": f"Bearer {token}"})
    assert response.status_code == 201
    doc_id = response.json()["id"]

    doc = db_session.get(Document, doc_id)
    assert doc is not None
    assert doc.file_name.endswith(os.path.splitext(filename)[1].lower())
    assert doc.original_file_name == filename

    file_resp = client.get(f"/api/documents/{doc_id}/file", headers={"Authorization": f"Bearer {token}"})
    assert file_resp.status_code == 200
    assert file_resp.headers["content-type"].startswith(expected_media_type)


def test_ocr_status_admin_only(client, db_session):
    student_token = make_student_token(client)
    resp = client.get("/api/documents/ocr-status", headers={"Authorization": f"Bearer {student_token}"})
    assert resp.status_code == 403

    admin_token = make_admin_token(client, db_session)
    resp = client.get("/api/documents/ocr-status", headers={"Authorization": f"Bearer {admin_token}"})
    assert resp.status_code == 200
    body = resp.json()
    assert "active_engine" in body
    assert "engines" in body
    assert "dependencies" in body
