from uuid import UUID

from pymongo.database import Database

from app.database.records import User, from_document, to_document, utc_now


class UserRepository:
    def __init__(self, db: Database):
        self.db = db

    def get_by_id(self, user_id: UUID) -> User | None:
        document = self.db["users"].find_one({"_id": str(user_id)})
        return from_document(User, document) if document else None

    def get_by_email(self, email: str) -> User | None:
        document = self.db["users"].find_one({"email": email.lower()})
        return from_document(User, document) if document else None

    def get_by_phone_number(self, phone_number: str) -> User | None:
        document = self.db["users"].find_one({"phone_number": phone_number})
        return from_document(User, document) if document else None

    def ensure_phone_number_index(self) -> None:
        self.db["users"].create_index(
            "phone_number",
            unique=True,
            sparse=True,
            name="uq_users_phone_number",
        )

    def add(self, user: User) -> User:
        self.db["users"].insert_one(to_document(user))
        return user

    def set_verified_phone(self, user_id: UUID, phone_number: str) -> None:
        result = self.db["users"].update_one(
            {"_id": str(user_id)},
            {
                "$set": {
                    "phone_number": phone_number,
                    "phone_verified": True,
                }
            },
        )
        if result.matched_count != 1:
            raise LookupError("User no longer exists")

    def update_password(self, user_id: UUID, password_hash: str) -> None:
        result = self.db["users"].update_one(
            {"_id": str(user_id)},
            {
                "$set": {"password_hash": password_hash},
                "$inc": {"auth_version": 1},
                "$currentDate": {"updated_at": True},
            },
        )
        if result.matched_count != 1:
            raise LookupError("User no longer exists")
