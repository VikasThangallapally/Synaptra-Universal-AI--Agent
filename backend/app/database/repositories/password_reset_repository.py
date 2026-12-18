import hashlib
import hmac
from datetime import datetime, timedelta, timezone

from pymongo.database import Database


class PasswordResetRepository:
    def __init__(
        self,
        db: Database,
        secret: str,
        ttl_minutes: int,
        resend_interval_seconds: int = 60,
    ):
        self.collection = db["password_reset_codes"]
        self.secret = secret
        self.ttl_minutes = ttl_minutes
        self.resend_interval_seconds = resend_interval_seconds
        self.collection.create_index(
            "expires_at",
            expireAfterSeconds=0,
            name="ttl_password_reset_codes",
        )

    def code_hash(self, email: str, code: str) -> str:
        payload = f"{email.lower()}:{code}".encode("utf-8")
        return hmac.new(self.secret.encode("utf-8"), payload, hashlib.sha256).hexdigest()

    def can_issue(self, email: str) -> bool:
        record = self.collection.find_one({"email": email.lower()})
        if record is None:
            return True
        resend_allowed_at = record.get("resend_allowed_at")
        if resend_allowed_at is None:
            return True
        if hasattr(resend_allowed_at, "tzinfo") and resend_allowed_at.tzinfo is None:
            resend_allowed_at = resend_allowed_at.replace(tzinfo=timezone.utc)
        return resend_allowed_at <= datetime.now(timezone.utc)

    def issue(self, email: str, code: str) -> None:
        now = datetime.now(timezone.utc)
        self.collection.update_one(
            {"email": email.lower()},
            {
                "$set": {
                    "code_hash": self.code_hash(email, code),
                    "expires_at": now + timedelta(minutes=self.ttl_minutes),
                    "resend_allowed_at": now + timedelta(seconds=self.resend_interval_seconds),
                    "attempts": 0,
                    "updated_at": now,
                },
                "$setOnInsert": {"created_at": now},
            },
            upsert=True,
        )

    def invalidate(self, email: str) -> None:
        self.collection.delete_one({"email": email.lower()})

    def verify(self, email: str, code: str) -> bool:
        record = self.collection.find_one({"email": email.lower()})
        if record is None:
            return False
        if record["expires_at"].replace(tzinfo=timezone.utc) <= datetime.now(timezone.utc):
            self.collection.delete_one({"email": email.lower()})
            return False
        if record.get("attempts", 0) >= 5:
            self.collection.delete_one({"email": email.lower()})
            return False
        if not hmac.compare_digest(record["code_hash"], self.code_hash(email, code)):
            self.collection.update_one(
                {"email": email.lower()},
                {"$inc": {"attempts": 1}},
            )
            return False
        self.collection.delete_one({"email": email.lower()})
        return True
