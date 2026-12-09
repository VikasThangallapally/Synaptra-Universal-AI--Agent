from typing import Literal, TypedDict


class AgentState(TypedDict, total=False):
    message: str
    mode: Literal["auto", "general", "document"]
    document_ids: list[str]
    intent: str
    response: str
    sources: list[dict]
    history: list[dict]
    execution_status: str
