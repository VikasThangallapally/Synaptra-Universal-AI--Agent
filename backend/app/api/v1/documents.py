from pathlib import Path
from uuid import UUID

from fastapi import APIRouter, Depends, HTTPException, status
from pydantic import BaseModel, Field
from pymongo.database import Database

from app.core.authentication import get_current_user
from app.database.mongo import get_db
from app.database.records import Document, Message, User, from_document, to_document
from app.rag.generation import generate_document_answer
from app.rag.retriever import retrieve_chunks
from app.services.chat_service import ChatService

router = APIRouter(prefix="/api/v1/documents", tags=["documents"])


class DocumentChatRequest(BaseModel):
    message: str
    document_ids: list[UUID] = Field(default_factory=list)
    conversation_id: UUID | None = None


@router.get("")
def list_documents(
    current_user: User = Depends(get_current_user),
    db: Database = Depends(get_db),
):
    documents = [
        from_document(Document, item)
        for item in db["documents"]
        .find({"user_id": str(current_user.id)})
        .sort("created_at", -1)
    ]
    return [
        {
            "id": str(item.id),
            "filename": item.filename,
            "processing_status": item.processing_status,
            "file_size": item.file_size,
            "created_at": item.created_at,
        }
        for item in documents
    ]


@router.get("/{document_id}")
def get_document(
    document_id: UUID,
    current_user: User = Depends(get_current_user),
    db: Database = Depends(get_db),
):
    document_data = db["documents"].find_one(
        {"_id": str(document_id), "user_id": str(current_user.id)}
    )
    if document_data is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Document not found")
    document = from_document(Document, document_data)
    return {
        "id": str(document.id),
        "filename": document.filename,
        "processing_status": document.processing_status,
        "file_size": document.file_size,
    }


@router.get("/{document_id}/status")
def document_status(
    document_id: UUID,
    current_user: User = Depends(get_current_user),
    db: Database = Depends(get_db),
):
    document_data = db["documents"].find_one(
        {"_id": str(document_id), "user_id": str(current_user.id)}
    )
    if document_data is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Document not found")
    document = from_document(Document, document_data)
    return {"document_id": str(document.id), "processing_status": document.processing_status}


@router.delete("/{document_id}", status_code=status.HTTP_204_NO_CONTENT)
def delete_document(
    document_id: UUID,
    current_user: User = Depends(get_current_user),
    db: Database = Depends(get_db),
):
    document_data = db["documents"].find_one(
        {"_id": str(document_id), "user_id": str(current_user.id)}
    )
    if document_data is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Document not found")
    document = from_document(Document, document_data)
    try:
        Path(document.storage_path).unlink(missing_ok=True)
    except OSError:
        pass
    db["document_chunks"].delete_many(
        {"document_id": str(document_id), "user_id": str(current_user.id)}
    )
    db["documents"].delete_one(
        {"_id": str(document_id), "user_id": str(current_user.id)}
    )


@router.post("/chat")
async def chat_documents(
    request: DocumentChatRequest,
    current_user: User = Depends(get_current_user),
    db: Database = Depends(get_db),
):
    selected_ids = set(request.document_ids)
    if selected_ids:
        owned_count = db["documents"].count_documents(
            {
                "user_id": str(current_user.id),
                "_id": {"$in": [str(item) for item in selected_ids]},
            }
        )
        if owned_count != len(selected_ids):
            raise HTTPException(status_code=status.HTTP_403_FORBIDDEN, detail="Document access denied")

    document_ids = [str(document_id) for document_id in selected_ids]
    chat_service = ChatService(db)
    conversation = chat_service.get_or_create_conversation(
        current_user.id,
        request.conversation_id,
        "document",
    )
    if conversation.conversation_type != "document":
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail="Conversation is not a document conversation",
        )

    user_message = Message(
        conversation_id=conversation.id,
        user_id=current_user.id,
        role="user",
        content=request.message,
    )
    db["messages"].insert_one(to_document(user_message))
    db["conversations"].update_one(
        {"_id": str(conversation.id), "user_id": str(current_user.id)},
        {"$set": {"updated_at": user_message.created_at}},
    )

    chunks = retrieve_chunks(
        db,
        current_user.id,
        request.message,
        document_ids or None,
    )
    answer = await generate_document_answer(request.message, chunks)
    source_document_ids = {chunk["document_id"] for chunk in chunks}
    source_documents = [
        from_document(Document, item)
        for item in db["documents"].find(
            {
                "user_id": str(current_user.id),
                "_id": {"$in": list(source_document_ids)},
            }
        )
    ] if source_document_ids else []
    filenames = {str(document.id): document.filename for document in source_documents}
    sources_by_reference = {}
    for chunk in chunks:
        source_id = chunk["document_id"]
        page = chunk["metadata"].get("page")
        key = (source_id, page)
        sources_by_reference[key] = {
            "document_id": source_id,
            "filename": filenames[source_id],
            "page": page,
        }
    sources = list(sources_by_reference.values())
    assistant_message = Message(
        conversation_id=conversation.id,
        user_id=current_user.id,
        role="assistant",
        content=answer,
        message_metadata={"sources": sources, "mode": "document"},
    )
    db["messages"].insert_one(to_document(assistant_message))
    db["conversations"].update_one(
        {"_id": str(conversation.id), "user_id": str(current_user.id)},
        {"$set": {"updated_at": assistant_message.created_at}},
    )
    return {
        "conversation_id": str(conversation.id),
        "response": answer,
        "sources": sources,
        "mode": "document",
        "execution_status": "completed",
    }
