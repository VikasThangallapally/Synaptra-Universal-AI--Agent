from uuid import UUID

from pymongo.database import Database

from app.database.records import Conversation, Message, from_document, to_document


class ChatRepository:
    def __init__(self, db: Database):
        self.db = db

    def get_conversation(self, conversation_id: UUID, user_id: UUID) -> Conversation | None:
        document = self.db["conversations"].find_one(
            {"_id": str(conversation_id), "user_id": str(user_id)}
        )
        return from_document(Conversation, document) if document else None

    def add_conversation(self, conversation: Conversation) -> Conversation:
        self.db["conversations"].insert_one(to_document(conversation))
        return conversation

    def add_message(self, message: Message) -> Message:
        self.db["messages"].insert_one(to_document(message))
        return message
