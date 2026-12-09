from tavily import TavilyClient
from tavily import (
    BadRequestError,
    InvalidAPIKeyError,
    MissingAPIKeyError,
    UsageLimitExceededError,
)
from requests.exceptions import RequestException

from app.config import get_settings


def web_search(query: str) -> dict:
    settings = get_settings()
    if not settings.web_search_enabled:
        return {"error": "Web search is disabled"}
    if not settings.tavily_api_key:
        return {"error": "Web search is not configured"}
    try:
        client = TavilyClient(api_key=settings.tavily_api_key)
        result = client.search(query=query, max_results=5)
        sources = []
        for index, item in enumerate(result.get("results", []), start=1):
            url = item.get("url")
            title = item.get("title")
            content = item.get("content")
            if not isinstance(url, str) or not isinstance(title, str) or not isinstance(content, str):
                continue
            sources.append(
                {
                    "source_id": f"S{index}",
                    "title": title,
                    "url": url,
                    "content": content,
                }
            )
        return {"results": sources}
    except (
        BadRequestError,
        InvalidAPIKeyError,
        MissingAPIKeyError,
        UsageLimitExceededError,
        RequestException,
    ):
        return {"error": "The web search provider is unavailable"}
