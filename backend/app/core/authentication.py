from datetime import datetime, timedelta, timezone
from typing import Literal
from uuid import UUID

from fastapi import Depends, HTTPException, status
from fastapi.security import HTTPAuthorizationCredentials, HTTPBearer
from jose import JWTError, jwt
from pymongo.database import Database

from app.config import get_settings
from app.database.mongo import get_db
from app.database.records import User
from app.database.repositories.user_repository import UserRepository


bearer_scheme = HTTPBearer(auto_error=False)


def create_token(
    subject: UUID,
    token_type: Literal["access", "refresh"],
    auth_version: int = 0,
) -> str:
    settings = get_settings()
    if token_type == "access":
        expires = timedelta(minutes=settings.access_token_expire_minutes)
    else:
        expires = timedelta(days=settings.refresh_token_expire_days)
    now = datetime.now(timezone.utc)
    payload = {
        "sub": str(subject),
        "type": token_type,
        "auth_version": auth_version,
        "iat": now,
        "exp": now + expires,
    }
    return jwt.encode(payload, settings.jwt_secret_key, algorithm=settings.jwt_algorithm)


def _decode_token_payload(
    token: str,
    expected_type: Literal["access", "refresh"],
) -> dict:
    settings = get_settings()
    try:
        payload = jwt.decode(
            token,
            settings.jwt_secret_key,
            algorithms=[settings.jwt_algorithm],
        )
        if payload.get("type") != expected_type:
            raise JWTError("Unexpected token type")
        return payload
    except (JWTError, KeyError, ValueError, TypeError):
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Invalid or expired authentication credentials",
        )


def decode_token(token: str, expected_type: Literal["access", "refresh"]) -> UUID:
    return UUID(_decode_token_payload(token, expected_type)["sub"])


def decode_token_auth_version(
    token: str,
    expected_type: Literal["access", "refresh"],
) -> int:
    version = _decode_token_payload(token, expected_type).get("auth_version", 0)
    if not isinstance(version, int) or version < 0:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Invalid or expired authentication credentials",
        )
    return version


def get_current_user(
    credentials: HTTPAuthorizationCredentials | None = Depends(bearer_scheme),
    db: Database = Depends(get_db),
) -> User:
    if credentials is None:
        raise HTTPException(status_code=status.HTTP_401_UNAUTHORIZED, detail="Not authenticated")
    user_id = decode_token(credentials.credentials, "access")
    user = UserRepository(db).get_by_id(user_id)
    if user is None or not user.is_active:
        raise HTTPException(status_code=status.HTTP_401_UNAUTHORIZED, detail="Inactive or unknown user")
    if decode_token_auth_version(credentials.credentials, "access") != user.auth_version:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Invalid or expired authentication credentials",
        )
    return user
