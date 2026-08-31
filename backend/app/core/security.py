"""Password hashing and login tokens.

Two separate jobs live here:

1. **Hashing passwords** so that a stolen database does not hand over anyone's
   password.
2. **Issuing tokens** so a user proves who they are on each request without
   sending their password every time.
"""

from __future__ import annotations

from datetime import datetime, timedelta, timezone
from typing import Any

import bcrypt
import jwt

from app.core.config import get_settings
from app.core.errors import InvalidInputError, RaiseIQError

#: bcrypt hashes at most 72 bytes and silently ignores anything beyond that.
#: Rather than truncate quietly - which would make two different long passwords
#: interchangeable - RaiseIQ refuses a password longer than this.
BCRYPT_MAX_PASSWORD_BYTES = 72

MIN_PASSWORD_LENGTH = 8



class AuthenticationError(RaiseIQError):
    """Login failed, or the token is missing/invalid/expired."""

    code = "authentication_failed"
    http_status = 401


class AuthorizationError(RaiseIQError):
    """The user is known, but their role does not permit this action."""

    code = "not_authorized"
    http_status = 403


def validate_password_strength(password: str) -> None:
    """Reject passwords that are too short or too long for bcrypt."""
    if len(password) < MIN_PASSWORD_LENGTH:
        raise InvalidInputError(
            f"Password must be at least {MIN_PASSWORD_LENGTH} characters long."
        )
    if len(password.encode("utf-8")) > BCRYPT_MAX_PASSWORD_BYTES:
        raise InvalidInputError(
            f"Password must be at most {BCRYPT_MAX_PASSWORD_BYTES} bytes long."
        )


def hash_password(password: str) -> str:
    """Turn a plain password into a stored hash.

    Each hash gets its own random salt, generated inside ``gensalt()``. That is
    why two users with the same password still get different hashes - so an
    attacker cannot tell they match, and cannot attack them both at once.
    """
    validate_password_strength(password)
    rounds = get_settings().bcrypt_rounds
    return bcrypt.hashpw(password.encode("utf-8"), bcrypt.gensalt(rounds=rounds)).decode()


def verify_password(password: str, hashed: str) -> bool:
    """Check a password against a stored hash.

    ``checkpw`` compares in constant time, so an attacker cannot learn how much
    of a guess was correct by measuring how long the answer took.
    """
    try:
        return bcrypt.checkpw(password.encode("utf-8"), hashed.encode("utf-8"))
    except (ValueError, TypeError):
        # A malformed stored hash must fail closed, never raise into the caller.
        return False


def create_access_token(subject: str, role: str, expires_minutes: int | None = None) -> str:
    """Issue a signed login token.

    The token is *signed*, not encrypted: anyone can read its contents, but only
    the server can produce a valid signature. So it may carry an id and a role -
    never a password or anything private.
    """
    settings = get_settings()
    minutes = expires_minutes or settings.access_token_expire_minutes
    now = datetime.now(timezone.utc)
    payload: dict[str, Any] = {
        "sub": subject,
        "role": role,
        "iat": now,
        "exp": now + timedelta(minutes=minutes),
    }
    return jwt.encode(payload, settings.secret_key, algorithm=settings.jwt_algorithm)


def decode_access_token(token: str) -> dict[str, Any]:
    """Verify a token's signature and expiry, and return its contents."""
    settings = get_settings()
    try:
        return jwt.decode(token, settings.secret_key, algorithms=[settings.jwt_algorithm])
    except jwt.ExpiredSignatureError as exc:
        raise AuthenticationError("Your session has expired. Please sign in again.") from exc
    except jwt.InvalidTokenError as exc:
        raise AuthenticationError("Your session is not valid. Please sign in again.") from exc
