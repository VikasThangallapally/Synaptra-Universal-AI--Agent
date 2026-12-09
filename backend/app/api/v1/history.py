from uuid import UUID

from fastapi import APIRouter, Depends, HTTPException, Query, status
from pydantic import BaseModel
from pymongo.database import Database

from app.core.authentication import get_current_user
from app.database.mongo import get_db
from app.database.records import Conversation, Message, User, from_document
from app.services.chat_service import conversation_title_from_message

router = APIRouter(prefix="/api/v1/history", tags=["history"])


class ConversationUpdate(BaseModel):
    title: str | None = None
    is_pinned: bool | None = None


@router.get("")
def list_history(
    limit: int = Query(default=20, ge=1, le=100),
    offset: int = Query(default=0, ge=0),
    current_user: User = Depends(get_current_user),
    db: Database = Depends(get_db),
):
    documents = list(
        db["conversations"]
        .find({"user_id": str(current_user.id)})
        .sort([("is_pinned", -1), ("updated_at", -1)])
        .skip(offset)
        .limit(limit)
    )
    conversations = []
    for item in documents:
        updates = {}
        if "is_pinned" not in item:
            updates["is_pinned"] = False
        if item.get("title") == "New conversation":
            first_message = db["messages"].find_one(
                {
                    "conversation_id": item["_id"],
                    "user_id": str(current_user.id),
                    "role": "user",
                },
                sort=[("created_at", 1)],
            )
            if first_message and first_message.get("content", "").strip():
                updates["title"] = conversation_title_from_message(
                    first_message["content"]
                )
        if updates:
            db["conversations"].update_one(
                {"_id": item["_id"], "user_id": str(current_user.id)},
                {"$set": updates},
            )
            item.update(updates)
        conversations.append(from_document(Conversation, item))
    return [
        {
            "id": str(item.id),
            "title": item.title,
            "conversation_type": item.conversation_type,
            "is_pinned": item.is_pinned,
            "created_at": item.created_at,
            "updated_at": item.updated_at,
        }
        for item in conversations
    ]


def _owned_conversation(db: Database, conversation_id: UUID, user_id: UUID) -> Conversation:
    document = db["conversations"].find_one(
        {"_id": str(conversation_id), "user_id": str(user_id)}
    )
    if document is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Conversation not found")
    return from_document(Conversation, document)


@router.get("/{conversation_id}")
def get_history(
    conversation_id: UUID,
    current_user: User = Depends(get_current_user),
    db: Database = Depends(get_db),
):
    conversation = _owned_conversation(db, conversation_id, current_user.id)
    return {
        "id": str(conversation.id),
        "title": conversation.title,
        "conversation_type": conversation.conversation_type,
        "is_pinned": conversation.is_pinned,
        "created_at": conversation.created_at,
        "updated_at": conversation.updated_at,
    }


@router.patch("/{conversation_id}")
def update_history(
    conversation_id: UUID,
    request: ConversationUpdate,
    current_user: User = Depends(get_current_user),
    db: Database = Depends(get_db),
):
    _owned_conversation(db, conversation_id, current_user.id)
    updates = {}
    if "title" in request.model_fields_set:
        title = (request.title or "").strip()
        if not title:
            raise HTTPException(
                status_code=status.HTTP_422_UNPROCESSABLE_ENTITY,
                detail="Conversation title must not be empty",
            )
        if len(title) > 120:
            raise HTTPException(
                status_code=status.HTTP_422_UNPROCESSABLE_ENTITY,
                detail="Conversation title must be 120 characters or fewer",
            )
        updates["title"] = title
    if "is_pinned" in request.model_fields_set:
        if request.is_pinned is None:
            raise HTTPException(
                status_code=status.HTTP_422_UNPROCESSABLE_ENTITY,
                detail="is_pinned must be true or false",
            )
        updates["is_pinned"] = request.is_pinned
    if not updates:
        raise HTTPException(
            status_code=status.HTTP_422_UNPROCESSABLE_ENTITY,
            detail="Provide a title or pin state to update",
        )
    db["conversations"].update_one(
        {"_id": str(conversation_id), "user_id": str(current_user.id)},
        {"$set": updates},
    )
    return {
        "id": str(conversation_id),
        "title": updates.get("title"),
        "is_pinned": updates.get("is_pinned"),
    }


@router.get("/{conversation_id}/messages")
def get_messages(
    conversation_id: UUID,
    limit: int = Query(default=50, ge=1, le=200),
    offset: int = Query(default=0, ge=0),
    current_user: User = Depends(get_current_user),
    db: Database = Depends(get_db),
):
    _owned_conversation(db, conversation_id, current_user.id)
    messages = [
        from_document(Message, item)
        for item in db["messages"]
        .find(
            {
                "conversation_id": str(conversation_id),
                "user_id": str(current_user.id),
            }
        )
        .sort("created_at", 1)
        .skip(offset)
        .limit(limit)
    ]
    return [
        {
            "id": str(item.id),
            "role": item.role,
            "content": item.content,
            "metadata": item.message_metadata,
            "created_at": item.created_at,
        }
        for item in messages
    ]


@router.delete("/{conversation_id}", status_code=status.HTTP_204_NO_CONTENT)
def delete_history(
    conversation_id: UUID,
    current_user: User = Depends(get_current_user),
    db: Database = Depends(get_db),
):
    _owned_conversation(db, conversation_id, current_user.id)
    db["messages"].delete_many(
        {
            "conversation_id": str(conversation_id),
            "user_id": str(current_user.id),
        }
    )
    db["agent_tasks"].update_many(
        {
            "conversation_id": str(conversation_id),
            "user_id": str(current_user.id),
        },
        {"$set": {"conversation_id": None}},
    )
    db["conversations"].delete_one(
        {"_id": str(conversation_id), "user_id": str(current_user.id)}
    )
