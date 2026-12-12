import logging

from fastapi import APIRouter, Depends, HTTPException, status
from pymongo.database import Database
from pymongo.errors import DuplicateKeyError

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
from app.services.auth_service import (
    AuthService,
    LoginRequest,
    PasswordResetConfirmRequest,
    PasswordResetRequest,
    PhoneNumberRequest,
    PhoneVerificationRequest,
    RefreshRequest,
    RegisterRequest,
    TokenResponse,
)
from app.services.twilio_verify import (
    OTPProviderError,
    check_sms_verification,
    send_sms_verification,
)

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


@router.post("/phone/send-verification")
def send_phone_verification(
    request: PhoneNumberRequest,
    current_user: User = Depends(get_current_user),
    db: Database = Depends(get_db),
):
    users = UserRepository(db)
    users.ensure_phone_number_index()
    if current_user.phone_verified:
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail="A verified phone number is already linked to this account",
        )
    existing_user = users.get_by_phone_number(request.phone_number)
    if existing_user is not None and existing_user.id != current_user.id:
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail="This phone number is already linked to another account",
        )
    try:
        send_sms_verification(request.phone_number)
    except OTPProviderError as exc:
        logger.error("Phone verification SMS failed (%s)", type(exc).__name__)
        raise HTTPException(
            status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
            detail="Could not send an SMS code. Check the Twilio configuration and try again.",
        ) from exc
    return {"detail": "Verification code sent."}


@router.post("/phone/verify")
def verify_phone(
    request: PhoneVerificationRequest,
    current_user: User = Depends(get_current_user),
    db: Database = Depends(get_db),
):
    users = UserRepository(db)
    if current_user.phone_verified:
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail="A verified phone number is already linked to this account",
        )
    try:
        approved = check_sms_verification(request.phone_number, request.code)
    except OTPProviderError as exc:
        logger.error("Phone verification code check failed (%s)", type(exc).__name__)
        raise HTTPException(
            status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
            detail="Could not verify the SMS code. Try again later.",
        ) from exc
    if not approved:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="The SMS code is invalid or expired",
        )
    try:
        users.set_verified_phone(current_user.id, request.phone_number)
    except DuplicateKeyError as exc:
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail="This phone number is already linked to another account",
        ) from exc
    return {"detail": "Phone number verified."}


@router.post("/password-reset/request", status_code=status.HTTP_202_ACCEPTED)
def request_password_reset(
    request: PasswordResetRequest,
    db: Database = Depends(get_db),
):
    user = UserRepository(db).get_by_email(str(request.email).lower())
    if user is not None and user.is_active and user.phone_number and user.phone_verified:
        try:
            send_sms_verification(user.phone_number)
        except OTPProviderError as exc:
            logger.error("Password reset SMS failed (%s)", type(exc).__name__)
    return {
        "detail": "If an account has a verified phone number, a code may arrive shortly.",
    }


@router.post("/password-reset/confirm")
def confirm_password_reset(
    request: PasswordResetConfirmRequest,
    db: Database = Depends(get_db),
):
    AuthService.validate_password(request.new_password)
    users = UserRepository(db)
    user = users.get_by_email(str(request.email).lower())
    if user is None or not user.is_active or not user.phone_number or not user.phone_verified:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="The code is invalid, expired, or could not be verified",
        )
    try:
        approved = check_sms_verification(user.phone_number, request.code)
    except OTPProviderError as exc:
        logger.error("Password reset code check failed (%s)", type(exc).__name__)
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="The code is invalid, expired, or could not be verified",
        ) from exc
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
