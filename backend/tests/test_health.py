from fastapi.testclient import TestClient
from pymongo.errors import PyMongoError

from app.main import app
from app.database.mongo import get_db


def test_root():
    with TestClient(app) as client:
        response = client.get("/")
        assert response.status_code == 200
        assert response.json() == {
            "status": "ok",
            "docs": "/docs",
            "health": "/health",
            "database_health": "/health/db",
        }


def test_health():
    with TestClient(app) as client:
        response = client.get("/health")
        assert response.status_code == 200
        assert response.json() == {"status": "ok"}


def test_ready():
    with TestClient(app) as client:
        response = client.get("/ready")
        assert response.status_code == 200
        assert response.json() == {"status": "ready"}


def test_versioned_health():
    with TestClient(app) as client:
        response = client.get("/api/v1/health")
        assert response.status_code == 200
        assert response.json()["status"] == "ok"


def test_database_health():
    class HealthyDatabase:
        name = "test"

        def command(self, _command):
            return {"ok": 1}

    def healthy_database():
        yield HealthyDatabase()

    app.dependency_overrides[get_db] = healthy_database
    try:
        with TestClient(app) as client:
            response = client.get("/health/db")
    finally:
        app.dependency_overrides.pop(get_db, None)

    assert response.status_code == 200
    assert response.json() == {"status": "healthy", "database": "test"}


def test_database_health_failure_is_sanitized(monkeypatch):
    class FailingDatabase:
        name = "test"

        def command(self, _command):
            raise PyMongoError("private connection detail")

    def failing_session():
        yield FailingDatabase()

    app.dependency_overrides[get_db] = failing_session
    try:
        with TestClient(app) as client:
            response = client.get("/health/db")
    finally:
        app.dependency_overrides.pop(get_db, None)

    assert response.status_code == 503
    assert response.json() == {"status": "unhealthy", "database": "test"}
    assert "private connection detail" not in response.text
