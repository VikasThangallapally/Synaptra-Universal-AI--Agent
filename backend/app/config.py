from functools import lru_cache
from typing import Literal

from pydantic import AliasChoices, Field, field_validator
from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    app_name: str = "Universal AI Agent Platform"
    app_env: str = "development"
    debug: bool = False

    database_url: str = ""
    mongodb_uri: str = ""
    mongodb_database: str = "universal_ai_agent"
    llm_provider: Literal["groq"] = "groq"
    groq_api_key: str = ""
    groq_model: str = Field(
        default="openai/gpt-oss-20b",
        validation_alias=AliasChoices("GROQ_MODEL", "GROQ_CHAT_MODEL"),
    )
    openai_api_key: str = ""
    openai_embedding_model: str = "text-embedding-3-small"
    embedding_provider: Literal["openai"] = "openai"
    embedding_dimensions: int = 1536
    tavily_api_key: str = ""
    web_search_enabled: bool = True

    jwt_secret_key: str = ""
    jwt_algorithm: str = "HS256"
    access_token_expire_minutes: int = 30
    refresh_token_expire_days: int = 7
    smtp_host: str = Field(default="smtp.gmail.com", validation_alias=AliasChoices("SMTP_HOST"))
    smtp_port: int = Field(default=587, validation_alias=AliasChoices("SMTP_PORT"))
    smtp_username: str = Field(
        default="",
        validation_alias=AliasChoices("SMTP_USERNAME", "SMTP_USER"),
    )
    smtp_password: str = Field(
        default="",
        validation_alias=AliasChoices("SMTP_PASSWORD", "SMTP_PASS"),
    )
    smtp_from_email: str = Field(
        default="",
        validation_alias=AliasChoices("SMTP_FROM_EMAIL", "SMTP_FROM"),
    )
    smtp_use_tls: bool = True
    password_reset_code_ttl_minutes: int = 10
    password_reset_resend_seconds: int = 60

    langsmith_tracing: bool = Field(
        default=False,
        validation_alias=AliasChoices("LANGSMITH_TRACING", "LANGCHAIN_TRACING_V2"),
    )
    langsmith_api_key: str = Field(
        default="",
        validation_alias=AliasChoices("LANGSMITH_API_KEY", "LANGCHAIN_API_KEY"),
    )
    langsmith_project: str = Field(
        default="universal-ai-agent",
        validation_alias=AliasChoices("LANGSMITH_PROJECT", "LANGCHAIN_PROJECT"),
    )
    langsmith_endpoint: str = "https://api.smith.langchain.com"

    cors_origins: list[str] = [
        "http://localhost:5173",
        "https://synaptra-universal-ai-agent.vercel.app",
    ]

    chunk_size: int = 1000
    chunk_overlap: int = 200
    retrieval_top_k: int = 5

    model_config = SettingsConfigDict(
        env_file=".env",
        env_file_encoding="utf-8",
        case_sensitive=False,
        extra="ignore",
    )

    @field_validator("cors_origins", mode="before")
    @classmethod
    def parse_cors_origins(cls, value):
        if isinstance(value, str):
            value = value.strip()
            if value.startswith("["):
                import json

                try:
                    parsed = json.loads(value)
                    if isinstance(parsed, list):
                        origins = [str(item).rstrip("/") for item in parsed]
                        production_origin = (
                            "https://synaptra-universal-ai-agent.vercel.app"
                        )
                        if production_origin not in origins:
                            origins.append(production_origin)
                        return origins
                except json.JSONDecodeError:
                    pass
            origins = [
                origin.strip().rstrip("/")
                for origin in value.split(",")
                if origin.strip()
            ]
        else:
            origins = [
                str(origin).rstrip("/")
                for origin in value
            ]
        production_origin = "https://synaptra-universal-ai-agent.vercel.app"
        if production_origin not in origins:
            origins.append(production_origin)
        return origins

    @field_validator("embedding_dimensions")
    @classmethod
    def require_supported_embedding_dimensions(cls, value: int) -> int:
        if value != 1536:
            raise ValueError("EMBEDDING_DIMENSIONS must be 1536 for text-embedding-3-small")
        return value

    @field_validator("openai_embedding_model")
    @classmethod
    def require_supported_embedding_model(cls, value: str) -> str:
        if value != "text-embedding-3-small":
            raise ValueError(
                "OPENAI_EMBEDDING_MODEL must be text-embedding-3-small"
            )
        return value

    def validate_runtime_configuration(self) -> None:
        required = {
            "MONGODB_URI": self.mongodb_uri,
            "GROQ_API_KEY": self.groq_api_key,
            "OPENAI_API_KEY": self.openai_api_key,
            "JWT_SECRET_KEY": self.jwt_secret_key,
        }
        missing = [name for name, value in required.items() if not value]
        if self.web_search_enabled and not self.tavily_api_key:
            missing.append("TAVILY_API_KEY")
        if missing:
            raise RuntimeError(
                "Missing required configuration: " + ", ".join(sorted(missing))
            )
        if len(self.jwt_secret_key) < 32:
            raise RuntimeError("JWT_SECRET_KEY must contain at least 32 characters")
        if not self.mongodb_uri.startswith(("mongodb://", "mongodb+srv://")):
            raise RuntimeError("MONGODB_URI must be a MongoDB connection URI")
        if not self.mongodb_database.strip():
            raise RuntimeError("MONGODB_DATABASE must not be empty")


@lru_cache
def get_settings() -> Settings:
    return Settings()
