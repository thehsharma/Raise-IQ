"""User administration (Module A). Admin only."""

from __future__ import annotations

from fastapi import APIRouter, Depends, Query
from sqlalchemy import select

from app.api.deps import CurrentUser, DbSession, require_roles
from app.core.errors import InvalidInputError, NotFoundError
from app.core.security import hash_password
from app.models import AuditAction, User, UserRole
from app.schemas.auth import UserCreate, UserResponse, UserUpdate
from app.services import audit

router = APIRouter(
    prefix="/users",
    tags=["administration"],
    dependencies=[Depends(require_roles(UserRole.ADMIN))],
)


@router.get("", response_model=list[UserResponse], summary="List users")
def list_users(db: DbSession, include_inactive: bool = Query(default=False)) -> list[UserResponse]:
    statement = select(User).order_by(User.full_name)
    if not include_inactive:
        statement = statement.where(User.is_active.is_(True))
    return [UserResponse.model_validate(u) for u in db.scalars(statement)]


@router.post("", response_model=UserResponse, status_code=201, summary="Create a user")
def create_user(payload: UserCreate, db: DbSession, actor: CurrentUser) -> UserResponse:
    email = payload.email.lower()
    if db.scalar(select(User).where(User.email == email)):
        raise InvalidInputError(f"A user with the email {email} already exists.")

    user = User(
        email=email,
        full_name=payload.full_name,
        hashed_password=hash_password(payload.password),
        role=payload.role,
    )
    db.add(user)
    db.flush()
    audit.record(
        db, action=AuditAction.CREATE, entity_type="user", entity_id=user.id, user=actor,
        summary=f"Created user {email} with role {payload.role.value}",
    )
    db.commit()
    db.refresh(user)
    return UserResponse.model_validate(user)


@router.patch("/{user_id}", response_model=UserResponse, summary="Update a user")
def update_user(
    user_id: int, payload: UserUpdate, db: DbSession, actor: CurrentUser
) -> UserResponse:
    user = db.get(User, user_id)
    if user is None:
        raise NotFoundError(f"No user with id {user_id}.")

    # Guard against an administrator removing their own access and locking
    # everyone out of user management.
    if user.id == actor.id and payload.role is not None and payload.role is not UserRole.ADMIN:
        raise InvalidInputError("You cannot remove your own administrator role.")
    if user.id == actor.id and payload.is_active is False:
        raise InvalidInputError("You cannot deactivate your own account.")

    before = {"full_name": user.full_name, "role": user.role.value, "is_active": user.is_active}
    if payload.full_name is not None:
        user.full_name = payload.full_name
    if payload.role is not None:
        user.role = payload.role
    if payload.is_active is not None:
        user.is_active = payload.is_active
    after = {"full_name": user.full_name, "role": user.role.value, "is_active": user.is_active}

    audit.record_field_changes(
        db, action=AuditAction.UPDATE, entity_type="user", entity_id=user.id,
        user=actor, before=before, after=after,
    )
    db.commit()
    db.refresh(user)
    return UserResponse.model_validate(user)
