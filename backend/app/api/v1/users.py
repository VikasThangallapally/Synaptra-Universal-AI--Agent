from fastapi import APIRouter, Depends

from app.core.authentication import get_current_user
from app.database.records import User
from app.database.schemas import UserResponse

router = APIRouter(prefix="/api/v1/users", tags=["users"])


@router.get("/me", response_model=UserResponse)
def get_profile(current_user: User = Depends(get_current_user)):
    return current_user
