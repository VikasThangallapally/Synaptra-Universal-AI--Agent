from datetime import datetime
from uuid import UUID

from pydantic import BaseModel, ConfigDict, Field


class ORMModel(BaseModel):
    model_config = ConfigDict(from_attributes=True)


class UserResponse(ORMModel):
    id: UUID
    full_name: str
    email: str
    is_active: bool
    created_at: datetime
    phone_number: str | None = None
    phone_verified: bool = False
