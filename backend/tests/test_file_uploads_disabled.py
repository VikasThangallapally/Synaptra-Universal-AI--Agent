def register_and_login(client, email):
    client.post(
        "/api/v1/auth/register",
        json={
            "full_name": "Document User",
            "email": email,
            "password": "SecurePass123",
        },
    )
    login = client.post(
        "/api/v1/auth/login",
        json={"email": email, "password": "SecurePass123"},
    )
    return {"Authorization": f"Bearer {login.json()['access_token']}"}


def test_document_upload_post_is_unavailable(client):
    response = client.post("/api/v1/documents/upload")

    assert response.status_code == 405
    assert response.headers["allow"] == "GET"


def test_image_upload_endpoint_is_removed(client):
    response = client.post("/api/v1/images/analyze")

    assert response.status_code == 404


def test_image_generation_endpoint_is_removed(client):
    response = client.post(
        "/api/v1/images/generate",
        json={"prompt": "A blue mountain"},
    )

    assert response.status_code == 404


def test_document_chat_persists_conversation_and_messages(auth_client, monkeypatch):
    monkeypatch.setattr(
        "app.api.v1.documents.retrieve_chunks",
        lambda *args, **kwargs: [],
    )
    headers = register_and_login(auth_client, "doc-chat@example.com")
    response = auth_client.post(
        "/api/v1/documents/chat",
        json={"message": "What does my document say?"},
        headers=headers,
    )

    assert response.status_code == 200
    conversation_id = response.json()["conversation_id"]
    assert conversation_id != "00000000-0000-0000-0000-000000000000"
    messages = auth_client.get(
        f"/api/v1/history/{conversation_id}/messages",
        headers=headers,
    )
    assert [item["role"] for item in messages.json()] == ["user", "assistant"]
