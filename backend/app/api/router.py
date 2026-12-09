from fastapi import APIRouter

from app.api.v1 import auth, users, chat, agents, documents, history, usage
from app.api.v1.health import router as health_router


api_router = APIRouter()
api_router.include_router(health_router)
api_router.include_router(auth.router)
api_router.include_router(users.router)
api_router.include_router(chat.router)
api_router.include_router(agents.router)
api_router.include_router(documents.router)
api_router.include_router(history.router)
api_router.include_router(usage.router)
