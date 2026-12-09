from functools import lru_cache
import logging

from langchain_core.tracers import LangChainTracer
from langsmith import Client

from app.config import get_settings


logger = logging.getLogger("universal_ai_agent.observability")


@lru_cache
def _get_tracer() -> LangChainTracer | None:
    settings = get_settings()
    if not settings.langsmith_tracing:
        return None
    if not settings.langsmith_api_key:
        logger.warning(
            "LangSmith tracing requested without an API key; tracing is disabled"
        )
        return None

    client = Client(
        api_url=settings.langsmith_endpoint,
        api_key=settings.langsmith_api_key,
        hide_inputs=lambda inputs: {},
        hide_outputs=lambda outputs: {},
    )
    return LangChainTracer(
        client=client,
        project_name=settings.langsmith_project,
    )


def tracing_callbacks() -> list[LangChainTracer]:
    tracer = _get_tracer()
    return [tracer] if tracer is not None else []


def configure_observability() -> None:
    settings = get_settings()
    if settings.langsmith_tracing and not settings.langsmith_api_key:
        logger.warning(
            "LangSmith tracing requested without an API key; tracing is disabled"
        )
