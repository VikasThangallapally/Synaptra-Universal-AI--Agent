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


def test_verified_phone_can_reset_password_with_sms_code(auth_client, monkeypatch):
    sent_numbers = []
    monkeypatch.setattr(
        "app.api.v1.auth.send_sms_verification",
        lambda phone_number: sent_numbers.append(phone_number),
    )
    monkeypatch.setattr(
        "app.api.v1.auth.check_sms_verification",
        lambda _phone_number, code: code == "123456",
    )

    registration = auth_client.post(
        "/api/v1/auth/register",
        json={
            "full_name": "Test User",
            "email": "sms-reset@example.com",
            "password": "SecurePass123",
        },
    )
    assert registration.status_code == 201
    login = auth_client.post(
        "/api/v1/auth/login",
        json={"email": "sms-reset@example.com", "password": "SecurePass123"},
    )
    headers = {"Authorization": f"Bearer {login.json()['access_token']}"}

    phone = "+14155550123"
    sent = auth_client.post(
        "/api/v1/auth/phone/send-verification",
        headers=headers,
        json={"phone_number": phone},
    )
    assert sent.status_code == 200
    verified = auth_client.post(
        "/api/v1/auth/phone/verify",
        headers=headers,
        json={"phone_number": phone, "code": "123456"},
    )
    assert verified.status_code == 200

    reset_requested = auth_client.post(
        "/api/v1/auth/password-reset/request",
        json={"email": "sms-reset@example.com"},
    )
    assert reset_requested.status_code == 202
    assert sent_numbers == [phone, phone]

    reset = auth_client.post(
        "/api/v1/auth/password-reset/confirm",
        json={
            "email": "sms-reset@example.com",
            "code": "123456",
            "new_password": "NewSecurePass456",
        },
    )
    assert reset.status_code == 200
    assert auth_client.post(
        "/api/v1/auth/login",
        json={"email": "sms-reset@example.com", "password": "SecurePass123"},
    ).status_code == 401
    assert auth_client.post(
        "/api/v1/auth/login",
        json={"email": "sms-reset@example.com", "password": "NewSecurePass456"},
    ).status_code == 200
    assert auth_client.get(
        "/api/v1/auth/me",
        headers=headers,
    ).status_code == 401
    assert auth_client.post(
        "/api/v1/auth/refresh",
        json={"refresh_token": login.json()["refresh_token"]},
    ).status_code == 401


def test_verified_phone_cannot_be_linked_to_another_account(auth_client, monkeypatch):
    monkeypatch.setattr("app.api.v1.auth.send_sms_verification", lambda _phone_number: None)
    monkeypatch.setattr("app.api.v1.auth.check_sms_verification", lambda _phone_number, _code: True)

    def create_account(email):
        registration = auth_client.post(
            "/api/v1/auth/register",
            json={
                "full_name": "Test User",
                "email": email,
                "password": "SecurePass123",
            },
        )
        assert registration.status_code == 201
        login = auth_client.post(
            "/api/v1/auth/login",
            json={"email": email, "password": "SecurePass123"},
        )
        return {"Authorization": f"Bearer {login.json()['access_token']}"}

    first_headers = create_account("phone-owner@example.com")
    second_headers = create_account("phone-other@example.com")
    phone = "+14155550124"

    assert auth_client.post(
        "/api/v1/auth/phone/send-verification",
        headers=first_headers,
        json={"phone_number": phone},
    ).status_code == 200
    assert auth_client.post(
        "/api/v1/auth/phone/verify",
        headers=first_headers,
        json={"phone_number": phone, "code": "123456"},
    ).status_code == 200
    conflict = auth_client.post(
        "/api/v1/auth/phone/send-verification",
        headers=second_headers,
        json={"phone_number": phone},
    )
    assert conflict.status_code == 409


def test_password_reset_does_not_send_to_unverified_phone(auth_client, monkeypatch):
    sent_numbers = []
    monkeypatch.setattr(
        "app.api.v1.auth.send_sms_verification",
        lambda phone_number: sent_numbers.append(phone_number),
    )
    registration = auth_client.post(
        "/api/v1/auth/register",
        json={
            "full_name": "Test User",
            "email": "unverified-reset@example.com",
            "password": "SecurePass123",
        },
    )
    assert registration.status_code == 201

    response = auth_client.post(
        "/api/v1/auth/password-reset/request",
        json={"email": "unverified-reset@example.com"},
    )

    assert response.status_code == 202
    assert sent_numbers == []


def test_phone_verification_requires_a_signed_in_user(auth_client):
    response = auth_client.post(
        "/api/v1/auth/phone/send-verification",
        json={"phone_number": "+14155550123"},
    )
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
