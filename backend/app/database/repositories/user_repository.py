from uuid import UUID

from pymongo.database import Database

from app.database.records import User, from_document, to_document


class UserRepository:
    def __init__(self, db: Database):
        self.db = db

    def get_by_id(self, user_id: UUID) -> User | None:
        document = self.db["users"].find_one({"_id": str(user_id)})
        return from_document(User, document) if document else None

    def get_by_email(self, email: str) -> User | None:
        document = self.db["users"].find_one({"email": email.lower()})
        return from_document(User, document) if document else None

    def add(self, user: User) -> User:
        self.db["users"].insert_one(to_document(user))
        return user
