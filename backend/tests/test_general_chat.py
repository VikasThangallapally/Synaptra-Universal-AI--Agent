
from app.tools.calculator import calculate_expression
from app.main import app


def register_and_login(client, email="chat@example.com"):
    client.post(
        "/api/v1/auth/register",
        json={
            "full_name": "Chat User",
            "email": email,
            "password": "SecurePass123",
        },
    )
    login = client.post(
        "/api/v1/auth/login",
        json={"email": email, "password": "SecurePass123"},
    )
    return {"Authorization": f"Bearer {login.json()['access_token']}"}


def test_calculator_tool():
    assert calculate_expression("What is 12 * (3 + 2)?") == 60


def test_general_chat_uses_mocked_provider(auth_client, monkeypatch):
    from langchain_core.messages import AIMessage

    async def fake_invoke_chat_model(messages):
        return AIMessage(content="Mocked answer")

    monkeypatch.setattr(
        "app.agents.general_agent.agent.invoke_chat_model",
        fake_invoke_chat_model,
    )
    headers = register_and_login(auth_client)
    response = auth_client.post(
        "/api/v1/chat",
        json={"message": "Explain machine learning", "mode": "general"},
        headers=headers,
    )
    assert response.status_code == 200
    body = response.json()
    assert body["conversation_id"]
    assert body["response"] == "Mocked answer"
    assert body["execution_status"] == "completed"

    history = auth_client.get("/api/v1/history", headers=headers)
    assert history.status_code == 200
    assert history.json()[0]["id"] == body["conversation_id"]
    assert history.json()[0]["title"] == "Explain machine learning"

    messages = auth_client.get(
        f"/api/v1/history/{body['conversation_id']}/messages",
        headers=headers,
    )
    assert [item["content"] for item in messages.json()] == [
        "Explain machine learning",
        "Mocked answer",
    ]


def test_calculation_chat(auth_client):
    headers = register_and_login(auth_client)
    response = auth_client.post(
        "/api/v1/chat",
        json={"message": "Calculate 12 + 8", "mode": "auto"},
        headers=headers,
    )
    assert response.status_code == 200


def test_conversation_is_not_accessible_to_another_user(auth_client):
    owner_headers = register_and_login(auth_client, "owner-chat@example.com")
    chat_response = auth_client.post(
        "/api/v1/chat",
        json={"message": "Calculate 2 + 3", "mode": "auto"},
        headers=owner_headers,
    )
    conversation_id = chat_response.json()["conversation_id"]

    other_headers = register_and_login(auth_client, "other-chat@example.com")
    response = auth_client.post(
        "/api/v1/chat",
        json={
            "message": "Calculate 3 + 4",
            "mode": "auto",
            "conversation_id": conversation_id,
        },
        headers=other_headers,
    )
    assert response.status_code == 404


def test_conversation_messages_are_not_visible_to_another_user(auth_client):
    owner_headers = register_and_login(auth_client, "history-owner@example.com")
    chat_response = auth_client.post(
        "/api/v1/chat",
        json={"message": "Calculate 2 + 3", "mode": "auto"},
        headers=owner_headers,
    )
    conversation_id = chat_response.json()["conversation_id"]

    other_headers = register_and_login(auth_client, "history-other@example.com")
    response = auth_client.get(
        f"/api/v1/history/{conversation_id}/messages",
        headers=other_headers,
    )

    assert response.status_code == 404


def test_conversation_can_be_renamed_pinned_and_deleted_by_its_owner(auth_client):
    owner_headers = register_and_login(auth_client, "history-actions@example.com")
    chat_response = auth_client.post(
        "/api/v1/chat",
        json={"message": "Calculate 2 + 3", "mode": "auto"},
        headers=owner_headers,
    )
    conversation_id = chat_response.json()["conversation_id"]
    path = f"/api/v1/history/{conversation_id}"

    rename = auth_client.patch(
        path,
        json={"title": "Project planning"},
        headers=owner_headers,
    )
    assert rename.status_code == 200
    assert rename.json()["title"] == "Project planning"

    pin = auth_client.patch(
        path,
        json={"is_pinned": True},
        headers=owner_headers,
    )
    assert pin.status_code == 200
    assert pin.json()["is_pinned"] is True
    history = auth_client.get("/api/v1/history", headers=owner_headers)
    assert history.json()[0]["is_pinned"] is True

    other_headers = register_and_login(auth_client, "history-actions-other@example.com")
    forbidden = auth_client.patch(
        path,
        json={"title": "Not yours"},
        headers=other_headers,
    )
    assert forbidden.status_code == 404

    deleted = auth_client.delete(path, headers=owner_headers)
    assert deleted.status_code == 204
    missing = auth_client.get(path, headers=owner_headers)
    assert missing.status_code == 404


def test_history_backfills_titles_and_pin_defaults_for_existing_conversations(auth_client):
    headers = register_and_login(auth_client, "history-backfill@example.com")
    chat_response = auth_client.post(
        "/api/v1/chat",
        json={"message": "Calculate 2 + 3", "mode": "auto"},
        headers=headers,
    )
    conversation_id = chat_response.json()["conversation_id"]
    from app.database.mongo import get_db

    database_generator = app.dependency_overrides[get_db]()
    try:
        database = next(database_generator)
        database["conversations"].update_one(
            {"_id": conversation_id},
            {"$set": {"title": "New conversation"}, "$unset": {"is_pinned": ""}},
        )
    finally:
        database_generator.close()

    response = auth_client.get("/api/v1/history", headers=headers)

    assert response.status_code == 200
    assert response.json()[0]["title"] == "Calculate 2 + 3"
    assert response.json()[0]["is_pinned"] is False
