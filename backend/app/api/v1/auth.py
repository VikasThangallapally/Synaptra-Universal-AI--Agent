import logging

from fastapi import APIRouter, Depends, HTTPException, status
from pymongo.database import Database
import secrets

from app.core.authentication import (
    decode_token,
    decode_token_auth_version,
    get_current_user,
)
from app.core.security import hash_password
from app.database.mongo import get_db
from app.database.records import User
from app.database.repositories.user_repository import UserRepository
from app.database.schemas import UserResponse
from app.database.repositories.password_reset_repository import PasswordResetRepository
from app.config import get_settings
from app.services.auth_service import (
    AuthService,
    LoginRequest,
    PasswordResetConfirmRequest,
    PasswordResetRequest,
    RefreshRequest,
    RegisterRequest,
    TokenResponse,
)
from app.services.smtp_email import EmailDeliveryError, send_password_reset_code

router = APIRouter(prefix="/api/v1/auth", tags=["auth"])
logger = logging.getLogger(__name__)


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


@router.post("/password-reset/request", status_code=status.HTTP_202_ACCEPTED)
def request_password_reset(
    request: PasswordResetRequest,
    db: Database = Depends(get_db),
):
    settings = get_settings()
    user = UserRepository(db).get_by_email(str(request.email).lower())
    if user is not None and user.is_active:
        code = f"{secrets.randbelow(1_000_000):06d}"
        reset_codes = PasswordResetRepository(
            db,
            settings.jwt_secret_key,
            settings.password_reset_code_ttl_minutes,
            settings.password_reset_resend_seconds,
        )
        if not reset_codes.can_issue(user.email):
            raise HTTPException(
                status_code=status.HTTP_429_TOO_MANY_REQUESTS,
                detail="Please wait before requesting another email code.",
            )
        reset_codes.issue(user.email, code)
        try:
            send_password_reset_code(user.email, code)
        except EmailDeliveryError as exc:
            logger.error("Password reset email delivery failed: %s", exc.log_detail)
            reset_codes.invalidate(user.email)
            raise HTTPException(
                status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
                detail=exc.public_detail,
            ) from exc
    return {
        "detail": "If an account with this email exists, a reset code has been sent.",
    }


@router.post("/password-reset/confirm")
def confirm_password_reset(
    request: PasswordResetConfirmRequest,
    db: Database = Depends(get_db),
):
    AuthService.validate_password(request.new_password)
    users = UserRepository(db)
    user = users.get_by_email(str(request.email).lower())
    if user is None or not user.is_active:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="The code is invalid, expired, or could not be verified",
        )
    settings = get_settings()
    reset_codes = PasswordResetRepository(
        db,
        settings.jwt_secret_key,
        settings.password_reset_code_ttl_minutes,
        settings.password_reset_resend_seconds,
    )
    approved = reset_codes.verify(user.email, request.code)
    if not approved:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="The code is invalid, expired, or could not be verified",
        )
    users.update_password(user.id, hash_password(request.new_password))
    return {"detail": "Password reset successfully. Sign in with your new password."}


@router.post("/refresh", response_model=TokenResponse)
def refresh(request: RefreshRequest, db: Database = Depends(get_db)):
    user_id = decode_token(request.refresh_token, "refresh")
    user = UserRepository(db).get_by_id(user_id)
    if (
        user is None
        or not user.is_active
        or decode_token_auth_version(request.refresh_token, "refresh") != user.auth_version
    ):
        raise HTTPException(status_code=status.HTTP_401_UNAUTHORIZED, detail="Inactive or unknown user")
    return AuthService(db).create_tokens(user)


@router.post("/logout")
def logout():
    return {"detail": "Successfully logged out"}


@router.get("/me", response_model=UserResponse)
def me(current_user: User = Depends(get_current_user)):
    return current_user
