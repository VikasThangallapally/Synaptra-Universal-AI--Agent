from fastapi import HTTPException, status

from app.database.records import User


def ensure_user(user_id, current_user: User) -> None:
    if str(user_id) != str(current_user.id):
        raise HTTPException(status_code=status.HTTP_403_FORBIDDEN, detail="Forbidden")
