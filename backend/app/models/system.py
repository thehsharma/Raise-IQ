"""Knowledge documents and the audit log (Modules N and Q)."""

from __future__ import annotations

from sqlalchemy import Enum as SAEnum, ForeignKey, Integer, String, Text
from sqlalchemy.orm import Mapped, mapped_column

from app.models.base import Base, TimestampMixin
from app.models.enums import AuditAction


class KnowledgeDocument(Base, TimestampMixin):
    """A company reference document the knowledge base can search.

    The full text is stored so that every answer can quote the exact passage it
    came from. An answer without a citation is indistinguishable from a
    hallucination, and staff will (rightly) not trust it.
    """

    __tablename__ = "knowledge_documents"

    id: Mapped[int] = mapped_column(primary_key=True)
    title: Mapped[str] = mapped_column(String(255), index=True, nullable=False)
    doc_type: Mapped[str | None] = mapped_column(String(64), index=True)
    filename: Mapped[str | None] = mapped_column(String(255))
    content: Mapped[str] = mapped_column(Text, nullable=False)
    uploaded_by_id: Mapped[int | None] = mapped_column(ForeignKey("users.id"))
    is_demo_data: Mapped[bool] = mapped_column(default=True, nullable=False)


class AuditLog(Base, TimestampMixin):
    """An append-only record of who changed what (Module Q).

    There is no update or delete path to this table anywhere in the codebase.
    An audit log that can be edited is not an audit log.
    """

    __tablename__ = "audit_logs"

    id: Mapped[int] = mapped_column(primary_key=True)
    user_id: Mapped[int | None] = mapped_column(ForeignKey("users.id"), index=True)
    #: Kept as text as well as a foreign key, so the record still reads
    #: correctly if the user account is later removed.
    user_email: Mapped[str | None] = mapped_column(String(255))

    action: Mapped[AuditAction] = mapped_column(
        SAEnum(AuditAction, native_enum=False, length=32), nullable=False, index=True
    )
    entity_type: Mapped[str] = mapped_column(String(64), index=True, nullable=False)
    entity_id: Mapped[int | None] = mapped_column(Integer, index=True)

    field_name: Mapped[str | None] = mapped_column(String(64))
    old_value: Mapped[str | None] = mapped_column(Text)
    new_value: Mapped[str | None] = mapped_column(Text)
    summary: Mapped[str | None] = mapped_column(Text)
