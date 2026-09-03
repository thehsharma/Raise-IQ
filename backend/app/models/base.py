"""Declarative base and shared column mixins."""

from __future__ import annotations

from datetime import datetime, timezone

from sqlalchemy import DateTime, func
from sqlalchemy.orm import DeclarativeBase, Mapped, mapped_column


def utcnow() -> datetime:
    """Timezone-aware current time.

    Naive datetimes are a classic source of bugs the moment a system is used in
    more than one timezone, so every timestamp here carries its zone.
    """
    return datetime.now(timezone.utc)


class Base(DeclarativeBase):
    """Parent class for every table."""


class TimestampMixin:
    """Adds created_at / updated_at to a model.

    A mixin rather than repeated columns: one definition, applied everywhere,
    so the behaviour cannot drift between tables.
    """

    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), default=utcnow, server_default=func.now(), nullable=False
    )
    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True),
        default=utcnow,
        onupdate=utcnow,
        server_default=func.now(),
        nullable=False,
    )
