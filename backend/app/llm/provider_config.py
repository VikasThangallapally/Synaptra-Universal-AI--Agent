from dataclasses import dataclass

from app.config import get_settings


@dataclass(frozen=True)
class ProviderConfig:
    groq_api_key: str
    groq_model: str
    openai_api_key: str
    embedding_model: str
    embedding_dimensions: int
    temperature: float = 0.2
    timeout_seconds: int = 60
    max_retries: int = 2


def get_provider_config() -> ProviderConfig:
    settings = get_settings()
    return ProviderConfig(
        groq_api_key=settings.groq_api_key,
        groq_model=settings.groq_model,
        openai_api_key=settings.openai_api_key,
        embedding_model=settings.openai_embedding_model,
        embedding_dimensions=settings.embedding_dimensions,
        timeout_seconds=60,
        max_retries=2,
    )
