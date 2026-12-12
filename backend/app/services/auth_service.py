import re

from fastapi import HTTPException, status
from pydantic import BaseModel, EmailStr, Field
from pymongo.database import Database

from app.core.authentication import create_token
from app.core.security import hash_password, verify_password
from app.database.records import User
from app.database.repositories.user_repository import UserRepository


PASSWORD_PATTERN = re.compile(r"^(?=.*[a-z])(?=.*[A-Z])(?=.*\d).{12,128}$")


class RegisterRequest(BaseModel):
    full_name: str = Field(min_length=1, max_length=255)
    email: EmailStr
    password: str


class LoginRequest(BaseModel):
    email: EmailStr
    password: str


class PhoneNumberRequest(BaseModel):
    phone_number: str = Field(pattern=r"^\+[1-9][0-9]{7,14}$")


class PhoneVerificationRequest(PhoneNumberRequest):
    code: str = Field(pattern=r"^[0-9]{4,10}$")


class PasswordResetRequest(BaseModel):
    email: EmailStr


class PasswordResetConfirmRequest(PasswordResetRequest):
    code: str = Field(pattern=r"^[0-9]{4,10}$")
    new_password: str


class RefreshRequest(BaseModel):
    refresh_token: str


class TokenResponse(BaseModel):
    access_token: str
    refresh_token: str
    token_type: str = "bearer"


class AuthService:
    def __init__(self, db: Database):
        self.db = db
        self.users = UserRepository(db)

    def register(self, request: RegisterRequest) -> User:
        self.validate_password(request.password)
        if self.users.get_by_email(str(request.email)) is not None:
            raise HTTPException(
                status_code=status.HTTP_409_CONFLICT,
                detail="An account with this email already exists",
            )
        user = User(
            full_name=request.full_name.strip(),
            email=str(request.email).lower(),
            password_hash=hash_password(request.password),
        )
        return self.users.add(user)

    @staticmethod
    def validate_password(password: str) -> None:
        if not PASSWORD_PATTERN.match(password):
            raise HTTPException(
                status_code=status.HTTP_400_BAD_REQUEST,
                detail="Password must be 12-128 characters and include uppercase, lowercase, and a number",
            )

    def login(self, request: LoginRequest) -> User | None:
        user = self.users.get_by_email(str(request.email))
        if user is None or not verify_password(request.password, user.password_hash):
            return None
        if not user.is_active:
            return None
        return user

    def create_tokens(self, user: User) -> TokenResponse:
        return TokenResponse(
            access_token=create_token(user.id, "access", user.auth_version),
            refresh_token=create_token(user.id, "refresh", user.auth_version),
        )
