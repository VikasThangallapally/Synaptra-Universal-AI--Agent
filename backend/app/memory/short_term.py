from uuid import UUID

from pymongo.database import Database

from app.database.records import Message, from_document


def load_short_term(
    db: Database,
    conversation_id: UUID,
    limit: int = 20,
) -> list[dict]:
    messages = [
        from_document(Message, item)
        for item in db["messages"]
        .find({"conversation_id": str(conversation_id)})
        .sort("created_at", -1)
        .limit(limit)
    ]
    return [
        {"role": item.role, "content": item.content}
        for item in reversed(messages)
    ]
