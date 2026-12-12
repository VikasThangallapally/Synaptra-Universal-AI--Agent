from dataclasses import asdict, dataclass, field, fields
from datetime import datetime, timezone
from typing import TypeVar
from uuid import UUID, uuid4


def utc_now() -> datetime:
    return datetime.now(timezone.utc)


@dataclass
class User:
    full_name: str
    email: str
    password_hash: str
    id: UUID = field(default_factory=uuid4)
    is_active: bool = True
    created_at: datetime = field(default_factory=utc_now)
    updated_at: datetime = field(default_factory=utc_now)
    phone_number: str | None = None
    phone_verified: bool = False
    auth_version: int = 0


@dataclass
class Conversation:
    user_id: UUID
    id: UUID = field(default_factory=uuid4)
    title: str = "New conversation"
    conversation_type: str = "general"
    is_pinned: bool = False
    created_at: datetime = field(default_factory=utc_now)
    updated_at: datetime = field(default_factory=utc_now)


@dataclass
class Message:
    conversation_id: UUID
    user_id: UUID
    role: str
    content: str
    id: UUID = field(default_factory=uuid4)
    message_metadata: dict = field(default_factory=dict)
    created_at: datetime = field(default_factory=utc_now)


@dataclass
class Document:
    user_id: UUID
    filename: str
    file_type: str
    storage_path: str
    file_size: int
    id: UUID = field(default_factory=uuid4)
    processing_status: str = "pending"
    created_at: datetime = field(default_factory=utc_now)


@dataclass
class DocumentChunk:
    document_id: UUID
    user_id: UUID
    chunk_text: str
    chunk_index: int
    embedding: list[float]
    id: UUID = field(default_factory=uuid4)
    chunk_metadata: dict = field(default_factory=dict)


@dataclass
class AgentTask:
    user_id: UUID
    agent_type: str
    task_status: str
    id: UUID = field(default_factory=uuid4)
    conversation_id: UUID | None = None
    execution_metadata: dict = field(default_factory=dict)
    created_at: datetime = field(default_factory=utc_now)
    completed_at: datetime | None = None


@dataclass
class UsageLog:
    user_id: UUID
    model_name: str
    id: UUID = field(default_factory=uuid4)
    input_tokens: int = 0
    output_tokens: int = 0
    estimated_cost: float = 0.0
    created_at: datetime = field(default_factory=utc_now)


@dataclass
class ToolExecution:
    user_id: UUID
    tool_name: str
    execution_status: str
    id: UUID = field(default_factory=uuid4)
    task_id: UUID | None = None
    execution_time: float = 0.0
    created_at: datetime = field(default_factory=utc_now)


Record = TypeVar("Record")

_UUID_FIELDS = {
    User: ("id",),
    Conversation: ("id", "user_id"),
    Message: ("id", "conversation_id", "user_id"),
    Document: ("id", "user_id"),
    DocumentChunk: ("id", "document_id", "user_id"),
    AgentTask: ("id", "user_id", "conversation_id"),
    UsageLog: ("id", "user_id"),
    ToolExecution: ("id", "user_id", "task_id"),
}


def _mongo_value(value):
    if isinstance(value, UUID):
        return str(value)
    if isinstance(value, dict):
        return {key: _mongo_value(item) for key, item in value.items()}
    if isinstance(value, list):
        return [_mongo_value(item) for item in value]
    return value


def to_document(record) -> dict:
    document = _mongo_value(asdict(record))
    if isinstance(record, User) and document.get("phone_number") is None:
        document.pop("phone_number")
    document["_id"] = document.pop("id")
    return document


def from_document(record_type: type[Record], document: dict) -> Record:
    values = {key: value for key, value in document.items() if key != "_id"}
    values["id"] = document["_id"]
    for name in _UUID_FIELDS[record_type]:
        if values.get(name) is not None:
            values[name] = UUID(values[name])
    return record_type(**values)
