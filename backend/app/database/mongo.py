from collections.abc import Generator

from pymongo import MongoClient
from pymongo.database import Database

from app.config import get_settings


settings = get_settings()
mongo_client = (
    MongoClient(
        settings.mongodb_uri,
        connectTimeoutMS=10000,
        serverSelectionTimeoutMS=10000,
        tz_aware=True,
    )
    if settings.mongodb_uri
    else None
)


def get_database() -> Database:
    if mongo_client is None:
        raise RuntimeError("MONGODB_URI must be configured")
    return mongo_client[settings.mongodb_database]


def close_mongo_client() -> None:
    if mongo_client is not None:
        mongo_client.close()


def get_db() -> Generator[Database, None, None]:
    yield get_database()


def initialize_database(database: Database | None = None) -> str:
    if database is None:
        database = get_database()
    database.command("ping")
    database["users"].create_index("email", unique=True, name="uq_users_email")
    database["users"].create_index(
        "phone_number",
        unique=True,
        sparse=True,
        name="uq_users_phone_number",
    )
    database["conversations"].create_index(
        [("user_id", 1), ("updated_at", -1)],
        name="ix_conversations_user_updated",
    )
    database["messages"].create_index(
        [("conversation_id", 1), ("created_at", 1)],
        name="ix_messages_conversation_created",
    )
    database["documents"].create_index(
        [("user_id", 1), ("created_at", -1)],
        name="ix_documents_user_created",
    )
    database["document_chunks"].create_index(
        [("user_id", 1), ("document_id", 1)],
        name="ix_chunks_user_document",
    )
    database["agent_tasks"].create_index(
        [("user_id", 1), ("created_at", -1)],
        name="ix_agent_tasks_user_created",
    )
    database["tool_executions"].create_index(
        [("user_id", 1), ("created_at", -1)],
        name="ix_tool_executions_user_created",
    )
    database["usage_logs"].create_index(
        [("user_id", 1), ("created_at", -1)],
        name="ix_usage_logs_user_created",
    )

    chunks = database["document_chunks"]
    indexes = list(chunks.list_search_indexes())
    if not any(index.get("name") == "document_chunks_vector_index" for index in indexes):
        chunks.create_search_index(
            {
                "name": "document_chunks_vector_index",
                "type": "vectorSearch",
                "definition": {
                    "fields": [
                        {
                            "type": "vector",
                            "path": "embedding",
                            "numDimensions": 1536,
                            "similarity": "cosine",
                        },
                        {"type": "filter", "path": "user_id"},
                        {"type": "filter", "path": "document_id"},
                    ]
                },
            }
        )
    return database.name
