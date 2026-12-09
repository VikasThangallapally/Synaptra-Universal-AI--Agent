from uuid import UUID

from pymongo.database import Database

from app.database.records import Document, from_document, to_document


class DocumentRepository:
    def __init__(self, db: Database):
        self.db = db

    def get(self, document_id: UUID, user_id: UUID) -> Document | None:
        document = self.db["documents"].find_one(
            {"_id": str(document_id), "user_id": str(user_id)}
        )
        return from_document(Document, document) if document else None

    def list_for_user(self, user_id: UUID) -> list[Document]:
        documents = self.db["documents"].find({"user_id": str(user_id)}).sort(
            "created_at", -1
        )
        return [from_document(Document, document) for document in documents]

    def add(self, document: Document) -> Document:
        self.db["documents"].insert_one(to_document(document))
        return document
