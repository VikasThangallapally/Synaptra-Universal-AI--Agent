from fastapi import HTTPException, status
from groq import APIConnectionError, APIStatusError, APITimeoutError, AuthenticationError, RateLimitError
from langchain_core.messages import BaseMessage
from langchain_groq import ChatGroq

from app.core.observability import tracing_callbacks
from app.llm.provider_config import get_provider_config


def create_chat_model():
    config = get_provider_config()
    return ChatGroq(
        model=config.groq_model,
        api_key=config.groq_api_key,
        temperature=config.temperature,
        timeout=config.timeout_seconds,
        max_retries=config.max_retries,
    )


async def invoke_chat_model(messages: list[BaseMessage]):
    model = create_chat_model()
    try:
        return await model.ainvoke(
            messages,
            config={"callbacks": tracing_callbacks()},
        )
    except RateLimitError:
        raise HTTPException(
            status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
            detail="The AI provider is rate limited; try again shortly",
        ) from None
    except (APITimeoutError, APIConnectionError):
        raise HTTPException(
            status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
            detail="The AI provider is temporarily unavailable",
        ) from None
    except AuthenticationError:
        raise HTTPException(
            status_code=status.HTTP_502_BAD_GATEWAY,
            detail="The AI provider rejected its configured credentials",
        ) from None
    except APIStatusError:
        raise HTTPException(
            status_code=status.HTTP_502_BAD_GATEWAY,
            detail="The AI provider could not complete the request",
        ) from None
