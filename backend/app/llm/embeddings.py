from langchain_openai import OpenAIEmbeddings

from app.llm.provider_config import get_provider_config


def create_embeddings():
    config = get_provider_config()
    if not config.openai_api_key:
        raise RuntimeError("OPENAI_API_KEY is required for document embeddings")
    return OpenAIEmbeddings(
        model=config.embedding_model,
        api_key=config.openai_api_key,
        dimensions=config.embedding_dimensions,
        timeout=config.timeout_seconds,
        max_retries=config.max_retries,
    )
