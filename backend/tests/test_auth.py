from fastapi.testclient import TestClient
from pymongo.errors import PyMongoError

from app.database.mongo import get_db
from app.main import app


def test_register_login_and_me(auth_client):
    registration = auth_client.post(
        "/api/v1/auth/register",
        json={
            "full_name": "Test User",
            "email": "test@example.com",
            "password": "SecurePass123",
        },
    )
    assert registration.status_code == 201

    login = auth_client.post(
        "/api/v1/auth/login",
        json={"email": "test@example.com", "password": "SecurePass123"},
    )
    assert login.status_code == 200
    tokens = login.json()

    me = auth_client.get(
        "/api/v1/auth/me",
        headers={"Authorization": f"Bearer {tokens['access_token']}"},
    )
    assert me.status_code == 200
    assert me.json()["email"] == "test@example.com"


def test_duplicate_email(auth_client):
    payload = {
        "full_name": "Test User",
        "email": "duplicate@example.com",
        "password": "SecurePass123",
    }
    assert auth_client.post("/api/v1/auth/register", json=payload).status_code == 201
    assert auth_client.post("/api/v1/auth/register", json=payload).status_code == 409


def test_unauthorized_auth_me(auth_client):
    response = auth_client.get("/api/v1/auth/me")
    assert response.status_code == 401


def test_invalid_registration_input_returns_cors_enabled_422(client):
    response = client.post(
        "/api/v1/auth/register",
        headers={"Origin": "http://localhost:5173"},
        json={
            "full_name": "Test User",
            "email": "not-an-email",
            "password": "SecurePass123",
        },
    )

    assert response.status_code == 422
    assert response.headers["access-control-allow-origin"] == "http://localhost:5173"
    assert "input" not in response.text


def test_weak_registration_password_returns_cors_enabled_400(client):
    response = client.post(
        "/api/v1/auth/register",
        headers={"Origin": "http://localhost:5173"},
        json={
            "full_name": "Test User",
            "email": "cors-check@example.com",
            "password": "weak",
        },
    )

    assert response.status_code == 400
    assert response.headers["access-control-allow-origin"] == "http://localhost:5173"
    assert "12-128 characters" in response.json()["detail"]


def test_database_failure_returns_cors_enabled_503():
    class FailingCollection:
        def find_one(self, *_args, **_kwargs):
            raise PyMongoError("private database detail")

    class FailingDatabase:
        def __getitem__(self, _collection):
            return FailingCollection()

    def failing_session():
        yield FailingDatabase()

    app.dependency_overrides[get_db] = failing_session
    try:
        with TestClient(app) as client:
            response = client.post(
                "/api/v1/auth/register",
                headers={"Origin": "http://localhost:5173"},
                json={
                    "full_name": "Test User",
                    "email": "cors-check@example.com",
                    "password": "SecurePass123",
                },
            )
    finally:
        app.dependency_overrides.pop(get_db, None)

    assert response.status_code == 503
    assert response.headers["access-control-allow-origin"] == "http://localhost:5173"
    assert response.json() == {"detail": "Database unavailable"}
    assert "private database detail" not in response.text
