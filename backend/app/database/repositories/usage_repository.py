from uuid import UUID

from pymongo.database import Database

from app.database.records import UsageLog, from_document, to_document


class UsageRepository:
    def __init__(self, db: Database):
        self.db = db

    def list_for_user(self, user_id: UUID) -> list[UsageLog]:
        documents = self.db["usage_logs"].find({"user_id": str(user_id)}).sort(
            "created_at", -1
        )
        return [from_document(UsageLog, document) for document in documents]

    def add(self, usage: UsageLog) -> UsageLog:
        self.db["usage_logs"].insert_one(to_document(usage))
        return usage
