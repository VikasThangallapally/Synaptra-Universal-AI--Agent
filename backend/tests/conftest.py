import os

import mongomock
import pytest
from fastapi.testclient import TestClient

# Isolate tests from developer credentials in .env and prevent outbound API calls.
os.environ.update(
    {
        "DATABASE_URL": "postgresql+psycopg://test:test@localhost/test",
        "MONGODB_URI": "mongodb://localhost/test",
        "MONGODB_DATABASE": "test",
        "LLM_PROVIDER": "groq",
        "GROQ_API_KEY": "test-groq-key",
        "GROQ_MODEL": "openai/gpt-oss-20b",
        "OPENAI_API_KEY": "test-openai-key",
        "OPENAI_EMBEDDING_MODEL": "text-embedding-3-small",
        "EMBEDDING_PROVIDER": "openai",
        "EMBEDDING_DIMENSIONS": "1536",
        "TAVILY_API_KEY": "test-tavily-key",
        "WEB_SEARCH_ENABLED": "true",
        "JWT_SECRET_KEY": "test-secret-value-that-is-at-least-thirty-two-characters",
        "LANGSMITH_TRACING": "false",
        "LANGSMITH_API_KEY": "",
        "CORS_ORIGINS": '["http://localhost:5173"]',
        "SMTP_HOST": "smtp.gmail.com",
        "SMTP_PORT": "587",
        "SMTP_USERNAME": "",
        "SMTP_PASSWORD": "",
        "SMTP_FROM_EMAIL": "",
        "SMTP_USE_TLS": "true",
        "PASSWORD_RESET_CODE_TTL_MINUTES": "10",
    }
)

from app.main import app
from app.database.mongo import get_db


@pytest.fixture
def client():
    with TestClient(app) as test_client:
        yield test_client


@pytest.fixture
def auth_client():
    client = mongomock.MongoClient()
    database = client["test"]
    database["users"].create_index("email", unique=True)

    def override_get_db():
        yield database

    app.dependency_overrides[get_db] = override_get_db
    with TestClient(app) as test_client:
        yield test_client
    app.dependency_overrides.clear()
    client.close()
