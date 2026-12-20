from unittest.mock import patch


def register_login(client, email, password="Password123!"):
    client.post("/api/auth/register", json={"name": "User", "email": email, "password": password})
    return client.post("/api/auth/login", json={"email": email, "password": password}).json()["access_token"]


def auth_header(token):
    return {"Authorization": f"Bearer {token}"}


def test_user_cannot_access_other_users_conversation(client):
    token_a = register_login(client, "usera@test.com")
    token_b = register_login(client, "userb@test.com")

    conv = client.post("/api/chat/conversations", json={}, headers=auth_header(token_a)).json()

    response = client.get(f"/api/chat/conversations/{conv['id']}", headers=auth_header(token_b))
    assert response.status_code == 404


def test_valid_question_is_processed_with_mocked_rag(client):
    token = register_login(client, "usrag@test.com")
    conv = client.post("/api/chat/conversations", json={}, headers=auth_header(token)).json()

    mocked_result = {
        "answer": "Students must maintain at least 75% attendance.",
        "sources": [
            {"document_id": 1, "document_title": "Examination Regulations 2026", "page_number": 12, "similarity_score": 0.91}
        ],
        "debug": {"retrieved_chunks": []},
    }

    with patch("app.services.chat_service.get_rag_service") as mock_get_service:
        mock_get_service.return_value.answer_question.return_value = mocked_result
        response = client.post(
            f"/api/chat/conversations/{conv['id']}/messages",
            json={"content": "What is the minimum attendance required?"},
            headers=auth_header(token),
        )

    assert response.status_code == 200
    body = response.json()
    assert "75%" in body["message"]["content"]
    assert body["message"]["role"] == "ASSISTANT"


def test_stale_pinecone_source_is_skipped_without_failing(client, db_session):
    from app.core.security import hash_password
    from app.models.document import Document, DocumentCategory, DocumentStatus
    from app.models.user import User, UserRole

    user = User(name="Owner", email="docowner@test.com", password_hash=hash_password("Password123!"), role=UserRole.ADMIN)
    db_session.add(user)
    db_session.commit()

    valid_doc = Document(
        title="Valid Policy",
        file_name="valid.pdf",
        original_file_name="valid.pdf",
        category=DocumentCategory.GENERAL,
        file_path="/tmp/valid.pdf",
        status=DocumentStatus.PROCESSED,
        uploaded_by=user.id,
    )
    db_session.add(valid_doc)
    db_session.commit()

    token = register_login(client, "stale@test.com")
    conv = client.post("/api/chat/conversations", json={}, headers=auth_header(token)).json()

    mocked_result = {
        "answer": "Minimum attendance is 75%.",
        "sources": [
            {"document_id": 9999.0, "document_title": "Deleted Doc", "page_number": 1.0, "similarity_score": 0.85},
            {"document_id": float(valid_doc.id), "document_title": valid_doc.title, "page_number": 2.0, "similarity_score": 0.90},
        ],
        "debug": {"retrieved_chunks": []},
    }

    with patch("app.services.chat_service.get_rag_service") as mock_get_service:
        mock_get_service.return_value.answer_question.return_value = mocked_result
        response = client.post(
            f"/api/chat/conversations/{conv['id']}/messages",
            json={"content": "What is the attendance rule?"},
            headers=auth_header(token),
        )

    from app.models.message import MessageSource

    assert response.status_code == 200
    msg_id = response.json()["message"]["id"]
    saved_sources = db_session.query(MessageSource).filter(MessageSource.message_id == msg_id).all()
    assert len(saved_sources) == 1
    assert saved_sources[0].document_id == valid_doc.id
    assert saved_sources[0].page_number == 2
