from uuid import UUID

from fastapi import HTTPException, status
from pydantic import BaseModel, Field
from pymongo.database import Database

from app.database.records import Conversation, Message, from_document, to_document
from app.services.agent_service import AgentService


class ChatRequest(BaseModel):
    message: str = Field(min_length=1, max_length=10000)
    conversation_id: UUID | None = None
    mode: str = Field(default="auto", pattern="^(auto|general|document)$")


class ChatResponse(BaseModel):
    conversation_id: UUID
    response: str
    agent_name: str
    mode: str
    execution_status: str
    sources: list[dict] = Field(default_factory=list)


def conversation_title_from_message(message: str) -> str:
    title = " ".join(message.split())
    return title if len(title) <= 60 else f"{title[:57].rstrip()}..."


class ChatService:
    def __init__(self, db: Database):
        self.db = db
        self.agent = AgentService()

    def get_or_create_conversation(
        self,
        user_id: UUID,
        conversation_id: UUID | None,
        conversation_type: str,
    ) -> Conversation:
        if conversation_id is not None:
            document = self.db["conversations"].find_one(
                {"_id": str(conversation_id), "user_id": str(user_id)}
            )
            if document is None:
                raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Conversation not found")
            return from_document(Conversation, document)

        title = "New conversation"
        conversation = Conversation(
            user_id=user_id,
            title=title,
            conversation_type=conversation_type,
        )
        self.db["conversations"].insert_one(to_document(conversation))
        return conversation

    def history(self, conversation: Conversation, limit: int = 20) -> list[dict]:
        messages = [
            from_document(Message, document)
            for document in self.db["messages"]
            .find({"conversation_id": str(conversation.id)})
            .sort("created_at", -1)
            .limit(limit)
        ]
        return [
            {"role": message.role, "content": message.content}
            for message in reversed(messages)
        ]

    async def run(self, user_id: UUID, request: ChatRequest) -> ChatResponse:
        conversation = self.get_or_create_conversation(
            user_id,
            request.conversation_id,
            "document" if request.mode == "document" else "general",
        )
        history = self.history(conversation)
        user_message = Message(
            conversation_id=conversation.id,
            user_id=user_id,
            role="user",
            content=request.message,
        )
        self.db["messages"].insert_one(to_document(user_message))
        if not history:
            title = conversation_title_from_message(request.message)
            self.db["conversations"].update_one(
                {"_id": str(conversation.id), "user_id": str(user_id)},
                {"$set": {"title": title}},
            )
            conversation.title = title
        self.db["conversations"].update_one(
            {"_id": str(conversation.id), "user_id": str(user_id)},
            {"$set": {"updated_at": user_message.created_at}},
        )

        result = await self.agent.run(
            message=request.message,
            mode=request.mode,
            history=history,
        )
        response_text = str(result.get("response", ""))
        intent = str(result.get("intent", "general"))
        sources = list(result.get("sources", []))
        execution_status = str(result.get("execution_status", "completed"))
        if intent == "document":
            agent_name = "document_agent"
        elif intent == "web_search":
            agent_name = "web_search"
        else:
            agent_name = "general_agent"

        assistant_message = Message(
            conversation_id=conversation.id,
            user_id=user_id,
            role="assistant",
            content=response_text,
            message_metadata={
                "intent": intent,
                "sources": sources,
                "execution_status": execution_status,
            },
        )
        self.db["messages"].insert_one(to_document(assistant_message))
        self.db["conversations"].update_one(
            {"_id": str(conversation.id), "user_id": str(user_id)},
            {"$set": {"updated_at": assistant_message.created_at}},
        )
        return ChatResponse(
            conversation_id=conversation.id,
            response=response_text,
            agent_name=agent_name,
            mode="document" if intent == "document" else "general",
            execution_status=execution_status,
            sources=sources,
        )
