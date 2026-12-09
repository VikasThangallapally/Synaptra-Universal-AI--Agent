import re


CURRENT_INFO_PATTERN = re.compile(
    r"\b(latest|today|current|now|recent|breaking|this week|202[5-9])\b",
    re.IGNORECASE,
)
CALCULATION_PATTERN = re.compile(
    r"(?:\bcalculate\b|\bcompute\b|\bwhat is\b.*[\d][\d+\-*/(). ]*)",
    re.IGNORECASE,
)


def determine_intent(
    message: str,
    mode: str,
    document_ids: list[str] | None,
    web_search_enabled: bool = True,
) -> str:
    if mode == "document" or document_ids:
        return "document"
    if CALCULATION_PATTERN.search(message):
        return "calculation"
    if CURRENT_INFO_PATTERN.search(message):
        return "web_search" if web_search_enabled else "web_search_disabled"
    return "general"
