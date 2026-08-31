"""Shared FastAPI dependencies: database session, current user, role checks."""

from __future__ import annotations

from collections.abc import Callable
from typing import Annotated

from fastapi import Depends
from fastapi.security import HTTPAuthorizationCredentials, HTTPBearer
from sqlalchemy.orm import Session

from app.core.security import AuthenticationError, AuthorizationError, decode_access_token
from app.db.session import get_db
from app.models import User, UserRole

#: ``auto_error=False`` so a missing token produces RaiseIQ's own JSON error
#: shape rather than FastAPI's default, keeping every error consistent.
bearer_scheme = HTTPBearer(auto_error=False)

DbSession = Annotated[Session, Depends(get_db)]


def get_current_user(
    db: DbSession,
    credentials: Annotated[HTTPAuthorizationCredentials | None, Depends(bearer_scheme)] = None,
) -> User:
    """Resolve the logged-in user from the Authorization header."""
    if credentials is None or not credentials.credentials:
        raise AuthenticationError("You must sign in to use this endpoint.")

    payload = decode_access_token(credentials.credentials)
    user_id = payload.get("sub")
    if user_id is None:
        raise AuthenticationError("Your session is not valid. Please sign in again.")

    user = db.get(User, int(user_id))
    if user is None:
        raise AuthenticationError("Your account no longer exists.")
    if not user.is_active:
        raise AuthenticationError("Your account has been deactivated.")
    return user


CurrentUser = Annotated[User, Depends(get_current_user)]


def require_roles(*allowed: UserRole) -> Callable[[User], User]:
    """Build a dependency that permits only the listed roles.

    Admin is always allowed without being listed, so a new endpoint can never
    accidentally lock the administrator out of their own system.

    Used as::

        @router.post("/approve", dependencies=[Depends(require_roles(UserRole.MANAGEMENT))])
    """
    permitted = set(allowed) | {UserRole.ADMIN}

    def dependency(user: CurrentUser) -> User:
        if user.role not in permitted:
            allowed_names = ", ".join(sorted(r.value for r in permitted))
            raise AuthorizationError(
                f"Your role ({user.role.value}) cannot perform this action. "
                f"Allowed roles: {allowed_names}."
            )
        return user

    return dependency
