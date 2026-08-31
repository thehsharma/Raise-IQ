"""Audit logging (Module Q).

Every action that changes money, specification or state gets a row here. The
table is append-only: there is no update or delete path anywhere in the
codebase, because an audit log that can be edited proves nothing.
"""

from __future__ import annotations

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.models import AuditAction, AuditLog, User


def record(
    db: Session,
    *,
    action: AuditAction,
    entity_type: str,
    entity_id: int | None = None,
    user: User | None = None,
    field_name: str | None = None,
    old_value: object = None,
    new_value: object = None,
    summary: str | None = None,
) -> AuditLog:
    """Write one audit entry.

    The caller is responsible for committing. That is deliberate: the audit row
    then lives in the same transaction as the change it describes, so either
    both are saved or neither is. An audit log that records changes which were
    later rolled back would be worse than none.
    """
    entry = AuditLog(
        user_id=user.id if user else None,
        user_email=user.email if user else None,
        action=action,
        entity_type=entity_type,
        entity_id=entity_id,
        field_name=field_name,
        old_value=None if old_value is None else str(old_value),
        new_value=None if new_value is None else str(new_value),
        summary=summary,
    )
    db.add(entry)
    return entry


def record_field_changes(
    db: Session,
    *,
    action: AuditAction,
    entity_type: str,
    entity_id: int,
    user: User | None,
    before: dict[str, object],
    after: dict[str, object],
) -> list[AuditLog]:
    """Write one entry per field that actually changed.

    Logging a whole object on every save buries the one number that moved. One
    row per changed field makes "who changed the margin, and from what?" a
    single query instead of a diff of two blobs.
    """
    entries: list[AuditLog] = []
    for field, new_value in after.items():
        old_value = before.get(field)
        if old_value == new_value:
            continue
        entries.append(
            record(
                db,
                action=action,
                entity_type=entity_type,
                entity_id=entity_id,
                user=user,
                field_name=field,
                old_value=old_value,
                new_value=new_value,
                summary=f"{field} changed",
            )
        )
    return entries


def history_for(db: Session, entity_type: str, entity_id: int) -> list[AuditLog]:
    """Every recorded change to one record, newest first."""
    return list(
        db.scalars(
            select(AuditLog)
            .where(AuditLog.entity_type == entity_type, AuditLog.entity_id == entity_id)
            .order_by(AuditLog.created_at.desc(), AuditLog.id.desc())
        )
    )
