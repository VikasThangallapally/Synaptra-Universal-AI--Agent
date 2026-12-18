from types import SimpleNamespace
import uuid
import asyncio

import httpx
import pytest
from fastapi import HTTPException
from groq import RateLimitError
from sqlalchemy.engine import make_url

from app.config import Settings, get_settings
from app.database.models import DocumentChunk
from app.llm import embeddings, model_factory
from app.rag.ingestion import ingest_document, validate_embedding_dimensions


def test_smtp_supports_legacy_render_variable_names(monkeypatch):
    monkeypatch.delenv("SMTP_USERNAME", raising=False)
    monkeypatch.delenv("SMTP_PASSWORD", raising=False)
    monkeypatch.delenv("SMTP_FROM_EMAIL", raising=False)
    monkeypatch.setenv("SMTP_USER", "legacy@gmail.com")
    monkeypatch.setenv("SMTP_PASS", "legacy-app-password")
    monkeypatch.setenv("SMTP_FROM", "legacy@gmail.com")
    get_settings.cache_clear()

    settings = Settings()

    assert settings.smtp_username == "legacy@gmail.com"
    assert settings.smtp_password == "legacy-app-password"
    assert settings.smtp_from_email == "legacy@gmail.com"


def test_groq_factory_never_builds_openai_chat(monkeypatch):
    captured = {}

    class FakeChatGroq:
        def __init__(self, **kwargs):
            captured.update(kwargs)

    monkeypatch.setattr(model_factory, "ChatGroq", FakeChatGroq)
    model_factory.create_chat_model()

    assert captured["model"] == "openai/gpt-oss-20b"
    assert captured["api_key"] == "test-groq-key"
    assert "base_url" not in captured


def test_embedding_factory_uses_openai_and_1536_dimensions(monkeypatch):
    captured = {}

    class FakeOpenAIEmbeddings:
        def __init__(self, **kwargs):
            captured.update(kwargs)

    monkeypatch.setattr(embeddings, "OpenAIEmbeddings", FakeOpenAIEmbeddings)
    embeddings.create_embeddings()

    assert captured["model"] == "text-embedding-3-small"
    assert captured["dimensions"] == 1536
    assert captured["api_key"] == "test-openai-key"


def test_embedding_dimension_is_enforced_by_settings():
    with pytest.raises(ValueError):
        Settings(embedding_dimensions=768)


def test_required_provider_configuration_loads_from_environment():
    settings = get_settings()
    assert settings.llm_provider == "groq"
    assert settings.groq_model == "openai/gpt-oss-20b"
    assert settings.embedding_provider == "openai"
    assert settings.openai_embedding_model == "text-embedding-3-small"
    assert settings.embedding_dimensions == 1536


def test_groq_model_uses_canonical_environment_name(monkeypatch):
    monkeypatch.setenv("GROQ_MODEL", "test-groq-model")

    settings = Settings(_env_file=None)

    assert settings.groq_model == "test-groq-model"


def test_langsmith_environment_variable_names_are_supported(monkeypatch):
    monkeypatch.setenv("LANGSMITH_TRACING", "true")
    monkeypatch.setenv("LANGSMITH_PROJECT", "test-project")
    monkeypatch.setenv("LANGSMITH_API_KEY", "test-langsmith-key")
    monkeypatch.setenv(
        "LANGSMITH_ENDPOINT", "https://api.smith.langchain.com"
    )
    settings = Settings(_env_file=None)
    assert settings.langsmith_tracing is True
    assert settings.langsmith_project == "test-project"
    assert settings.langsmith_api_key == "test-langsmith-key"
    assert settings.langsmith_endpoint == "https://api.smith.langchain.com"


def test_ingestion_rejects_wrong_embedding_dimensions():
    with pytest.raises(ValueError, match="expected 1536"):
        validate_embedding_dimensions([0.0] * 1535)


def test_pgvector_schema_uses_1536_dimensions():
    assert DocumentChunk.__table__.c.embedding.type.dim == 1536


def test_postgres_connection_url_is_parseable():
    settings = get_settings()
    parsed = make_url(settings.database_url)
    assert parsed.drivername in {"postgresql", "postgresql+psycopg"}


def test_session_pooler_url_uses_psycopg3():
    from app.database.connection import _normalize_database_url

    url = _normalize_database_url(
        "postgresql://postgres.project-ref:pa%40ss@aws-1-us-west-1.pooler.supabase.com:5432/postgres?sslmode=require"
    )
    parsed = make_url(url)

    assert parsed.drivername == "postgresql+psycopg"
    assert parsed.host == "aws-1-us-west-1.pooler.supabase.com"
    assert parsed.port == 5432


def test_postgres_scheme_passes_runtime_configuration_validation():
    settings = Settings(
        _env_file=None,
        database_url="postgres://postgres.project-ref:encoded-password@aws-1-us-west-1.pooler.supabase.com:5432/postgres",
        groq_api_key="test-groq-key",
        openai_api_key="test-openai-key",
        jwt_secret_key="test-secret-value-that-is-at-least-thirty-two-characters",
        web_search_enabled=False,
    )

    settings.validate_runtime_configuration()


def test_ingestion_uses_mocked_openai_vectors(tmp_path, monkeypatch):
    class FakeEmbeddings:
        def embed_documents(self, texts):
            assert texts
            return [[0.0] * 1536 for _ in texts]

    class FakeCollection:
        def __init__(self):
            self.documents = []

        def insert_many(self, documents):
            self.documents.extend(documents)

    class FakeDatabase:
        def __init__(self):
            self.collections = {"document_chunks": FakeCollection()}

        def __getitem__(self, collection):
            return self.collections[collection]

    from app.rag import ingestion

    monkeypatch.setattr(ingestion, "create_embeddings", FakeEmbeddings)
    path = tmp_path / "source.txt"
    path.write_text("A document chunk for embedding.", encoding="utf-8")
    document = SimpleNamespace(id=uuid.uuid4(), user_id=uuid.uuid4())
    db = FakeDatabase()

    status = ingest_document(db, document, path, ".txt")

    assert status == "completed"
    chunks = db["document_chunks"].documents
    assert len(chunks) == 1
    assert len(chunks[0]["embedding"]) == 1536


def test_groq_rate_limit_returns_service_unavailable(monkeypatch):
    class RateLimitedModel:
        async def ainvoke(self, messages, config):
            raise RateLimitError(
                "rate limit",
                response=httpx.Response(
                    429,
                    request=httpx.Request("POST", "https://api.groq.com/openai/v1/chat/completions"),
                ),
                body={"error": "rate limit"},
            )

    monkeypatch.setattr(model_factory, "create_chat_model", lambda: RateLimitedModel())

    with pytest.raises(HTTPException) as raised:
        asyncio.run(model_factory.invoke_chat_model([]))

    assert raised.value.status_code == 503
    assert "rate limit" in raised.value.detail.lower()
