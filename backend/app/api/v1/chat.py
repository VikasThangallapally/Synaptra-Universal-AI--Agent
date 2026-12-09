from fastapi import APIRouter, Depends
from pymongo.database import Database

from app.core.authentication import get_current_user
from app.database.mongo import get_db
from app.database.records import User
from app.services.chat_service import ChatRequest, ChatResponse, ChatService

router = APIRouter(prefix="/api/v1", tags=["chat"])


@router.post("/chat", response_model=ChatResponse)
async def chat(
    request: ChatRequest,
    current_user: User = Depends(get_current_user),
    db: Database = Depends(get_db),
):
    return await ChatService(db).run(current_user.id, request)
