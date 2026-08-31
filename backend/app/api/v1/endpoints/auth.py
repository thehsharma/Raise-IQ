"""Login and account endpoints (Module A)."""

from __future__ import annotations

from fastapi import APIRouter
from sqlalchemy import select

from app.api.deps import CurrentUser, DbSession
from app.core.config import get_settings
from app.core.security import (
    AuthenticationError,
    create_access_token,
    hash_password,
    verify_password,
)
from app.models import AuditAction, User
from app.schemas.auth import LoginRequest, PasswordChange, TokenResponse, UserResponse
from app.services import audit

router = APIRouter(prefix="/auth", tags=["authentication"])


@router.post("/login", response_model=TokenResponse, summary="Sign in")
def login(payload: LoginRequest, db: DbSession) -> TokenResponse:
    """Exchange an email and password for an access token.

    Note the deliberately vague failure message. Saying "no such user" would
    let anyone test which email addresses have accounts, which is free
    reconnaissance for an attacker.
    """
    user = db.scalar(select(User).where(User.email == payload.email.lower()))

    if user is None or not verify_password(payload.password, user.hashed_password):
        raise AuthenticationError("Incorrect email or password.")
    if not user.is_active:
        raise AuthenticationError("Your account has been deactivated.")

    settings = get_settings()
    token = create_access_token(subject=str(user.id), role=user.role.value)

    audit.record(
        db, action=AuditAction.LOGIN, entity_type="user", entity_id=user.id, user=user,
        summary="Signed in",
    )
    db.commit()

    return TokenResponse(
        access_token=token,
        expires_in_minutes=settings.access_token_expire_minutes,
        user=UserResponse.model_validate(user),
    )


@router.get("/me", response_model=UserResponse, summary="Current signed-in user")
def me(user: CurrentUser) -> UserResponse:
    """Who am I? Used by the frontend to decide which navigation to show."""
    return UserResponse.model_validate(user)


@router.post("/change-password", response_model=UserResponse, summary="Change own password")
def change_password(payload: PasswordChange, user: CurrentUser, db: DbSession) -> UserResponse:
    """Change your own password, proving you know the current one."""
    if not verify_password(payload.current_password, user.hashed_password):
        raise AuthenticationError("Your current password is incorrect.")

    user.hashed_password = hash_password(payload.new_password)
    audit.record(
        db, action=AuditAction.UPDATE, entity_type="user", entity_id=user.id, user=user,
        field_name="password", summary="Password changed",
    )
    db.commit()
    db.refresh(user)
    return UserResponse.model_validate(user)
