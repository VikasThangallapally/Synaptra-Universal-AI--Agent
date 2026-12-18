import os

from fastapi.testclient import TestClient
from pymongo.errors import PyMongoError

from app.config import get_settings
from app.database.records import User, from_document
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


def test_existing_user_record_ignores_legacy_phone_fields():
    legacy_document = {
        "_id": "12345678-1234-1234-1234-123456789abc",
        "full_name": "Legacy User",
        "email": "legacy@example.com",
        "password_hash": "hash",
        "is_active": True,
        "phone_number": "+14155550123",
        "phone_verified": True,
    }
    user = from_document(User, legacy_document)
    assert user.email == "legacy@example.com"
    assert user.full_name == "Legacy User"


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


def test_email_code_can_reset_password(auth_client, monkeypatch):
    sent_codes = []
    monkeypatch.setattr(
        "app.api.v1.auth.send_password_reset_code",
        lambda email, code: sent_codes.append((email, code)),
    )

    registration = auth_client.post(
        "/api/v1/auth/register",
        json={
            "full_name": "Test User",
            "email": "email-reset@example.com",
            "password": "SecurePass123",
        },
    )
    assert registration.status_code == 201
    login = auth_client.post(
        "/api/v1/auth/login",
        json={"email": "email-reset@example.com", "password": "SecurePass123"},
    )
    headers = {"Authorization": f"Bearer {login.json()['access_token']}"}

    reset_requested = auth_client.post(
        "/api/v1/auth/password-reset/request",
        json={"email": "email-reset@example.com"},
    )
    assert reset_requested.status_code == 202
    assert len(sent_codes) == 1
    assert sent_codes[0][0] == "email-reset@example.com"
    code = sent_codes[0][1]
    assert len(code) == 6

    reset = auth_client.post(
        "/api/v1/auth/password-reset/confirm",
        json={
            "email": "email-reset@example.com",
            "code": code,
            "new_password": "NewSecurePass456",
        },
    )
    assert reset.status_code == 200
    assert auth_client.post(
        "/api/v1/auth/login",
        json={"email": "email-reset@example.com", "password": "SecurePass123"},
    ).status_code == 401
    assert auth_client.post(
        "/api/v1/auth/login",
        json={"email": "email-reset@example.com", "password": "NewSecurePass456"},
    ).status_code == 200
    assert auth_client.get("/api/v1/auth/me", headers=headers).status_code == 401


def test_password_reset_does_not_reveal_unknown_accounts(auth_client, monkeypatch):
    sent = []
    monkeypatch.setattr(
        "app.api.v1.auth.send_password_reset_code",
        lambda email, code: sent.append((email, code)),
    )
    response = auth_client.post(
        "/api/v1/auth/password-reset/request",
        json={"email": "unknown-reset@example.com"},
    )
    assert response.status_code == 202
    assert sent == []


def test_invalid_email_reset_code_is_rejected(auth_client, monkeypatch):
    monkeypatch.setattr(
        "app.api.v1.auth.send_password_reset_code",
        lambda _email, _code: None,
    )
    auth_client.post(
        "/api/v1/auth/register",
        json={
            "full_name": "Test User",
            "email": "invalid-code@example.com",
            "password": "SecurePass123",
        },
    )
    auth_client.post(
        "/api/v1/auth/password-reset/request",
        json={"email": "invalid-code@example.com"},
    )
    response = auth_client.post(
        "/api/v1/auth/password-reset/confirm",
        json={
            "email": "invalid-code@example.com",
            "code": "000000",
            "new_password": "NewSecurePass456",
        },
    )
    assert response.status_code == 400


def test_smtp_delivery_failure_is_reported(auth_client, monkeypatch):
    from app.services.smtp_email import EmailDeliveryError

    auth_client.post(
        "/api/v1/auth/register",
        json={
            "full_name": "Test User",
            "email": "smtp-failure@example.com",
            "password": "SecurePass123",
        },
    )

    def fail_delivery(_email, _code):
        raise EmailDeliveryError("SMTP unavailable")

    monkeypatch.setattr("app.api.v1.auth.send_password_reset_code", fail_delivery)
    response = auth_client.post(
        "/api/v1/auth/password-reset/request",
        json={"email": "smtp-failure@example.com"},
    )

    assert response.status_code == 503
    assert "SMTP" in response.json()["detail"]


def test_smtp_password_reset_email(monkeypatch):
    from app.services.smtp_email import send_password_reset_code

    sent = {}

    class FakeSMTP:
        def __init__(self, host, port, timeout):
            sent["connection"] = (host, port, timeout)

        def __enter__(self):
            return self

        def __exit__(self, *_args):
            return False

        def starttls(self):
            sent["tls"] = True

        def login(self, username, password):
            sent["login"] = (username, password)

        def send_message(self, message):
            sent["recipient"] = message["To"]
            sent["sender"] = message["From"]
            sent["body"] = message.get_content()

    os.environ.update(
        {
            "SMTP_HOST": "smtp.gmail.com",
            "SMTP_PORT": "587",
            "SMTP_USERNAME": "test@gmail.com",
            "SMTP_PASSWORD": "test-app-password",
            "SMTP_FROM_EMAIL": "test@gmail.com",
            "SMTP_USE_TLS": "true",
        }
    )
    get_settings.cache_clear()
    monkeypatch.setattr("app.services.smtp_email.smtplib.SMTP", FakeSMTP)

    send_password_reset_code("user@example.com", "123456")

    assert sent["connection"] == ("smtp.gmail.com", 587, 10)
    assert sent["tls"] is True
    assert sent["login"] == ("test@gmail.com", "test-app-password")
    assert sent["recipient"] == "user@example.com"
    assert sent["sender"] == "test@gmail.com"
    assert "123456" in sent["body"]


def test_password_reset_resend_is_limited(auth_client, monkeypatch):
    monkeypatch.setattr(
        "app.api.v1.auth.send_password_reset_code",
        lambda _email, _code: None,
    )
    auth_client.post(
        "/api/v1/auth/register",
        json={
            "full_name": "Test User",
            "email": "resend-limit@example.com",
            "password": "SecurePass123",
        },
    )
    first = auth_client.post(
        "/api/v1/auth/password-reset/request",
        json={"email": "resend-limit@example.com"},
    )
    second = auth_client.post(
        "/api/v1/auth/password-reset/request",
        json={"email": "resend-limit@example.com"},
    )
    assert first.status_code == 202
    assert second.status_code == 429
    assert "wait" in second.json()["detail"].lower()


def test_password_reset_invalid_codes_are_limited(auth_client, monkeypatch):
    sent_codes = []
    monkeypatch.setattr(
        "app.api.v1.auth.send_password_reset_code",
        lambda _email, code: sent_codes.append(code),
    )
    auth_client.post(
        "/api/v1/auth/register",
        json={
            "full_name": "Test User",
            "email": "attempt-limit@example.com",
            "password": "SecurePass123",
        },
    )
    auth_client.post(
        "/api/v1/auth/password-reset/request",
        json={"email": "attempt-limit@example.com"},
    )
    for _attempt in range(5):
        response = auth_client.post(
            "/api/v1/auth/password-reset/confirm",
            json={
                "email": "attempt-limit@example.com",
                "code": "000000",
                "new_password": "NewSecurePass456",
            },
        )
        assert response.status_code == 400

    response = auth_client.post(
        "/api/v1/auth/password-reset/confirm",
        json={
            "email": "attempt-limit@example.com",
            "code": sent_codes[0],
            "new_password": "NewSecurePass456",
        },
    )
    assert response.status_code == 400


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
