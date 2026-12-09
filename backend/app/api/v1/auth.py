from fastapi import APIRouter, Depends, HTTPException, status
from pymongo.database import Database

from app.core.authentication import create_token, decode_token, get_current_user
from app.database.mongo import get_db
from app.database.records import User
from app.database.repositories.user_repository import UserRepository
from app.database.schemas import UserResponse
from app.services.auth_service import (
    AuthService,
    LoginRequest,
    RefreshRequest,
    RegisterRequest,
    TokenResponse,
)

router = APIRouter(prefix="/api/v1/auth", tags=["auth"])


@router.post("/register", response_model=UserResponse, status_code=status.HTTP_201_CREATED)
def register(request: RegisterRequest, db: Database = Depends(get_db)):
    return AuthService(db).register(request)


@router.post("/login", response_model=TokenResponse)
def login(request: LoginRequest, db: Database = Depends(get_db)):
    user = AuthService(db).login(request)
    if user is None:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Invalid email or password",
        )
    return AuthService(db).create_tokens(user)


@router.post("/refresh", response_model=TokenResponse)
def refresh(request: RefreshRequest, db: Database = Depends(get_db)):
    user_id = decode_token(request.refresh_token, "refresh")
    user = UserRepository(db).get_by_id(user_id)
    if user is None or not user.is_active:
        raise HTTPException(status_code=status.HTTP_401_UNAUTHORIZED, detail="Inactive or unknown user")
    return AuthService(db).create_tokens(user)


@router.post("/logout")
def logout():
    return {"detail": "Successfully logged out"}


@router.get("/me", response_model=UserResponse)
def me(current_user: User = Depends(get_current_user)):
    return current_user
