"""WhatsApp conversation records (Module U).

Two tables, and the reason for each:

``whatsapp_contacts``
    A phone number that has messaged the business. Kept separate from
    ``customers`` because the two are genuinely different things: a number that
    sends an enquiry is not yet a customer, and one customer may message from
    several numbers. The link between them is set by a person, not guessed.

``whatsapp_messages``
    Every message in and out, stored verbatim. This is the audit trail for a
    channel where the customer's own words are the source document - if an
    enquiry is later disputed, the message that started it must still be
    readable exactly as it arrived.
"""

from __future__ import annotations

from datetime import datetime
from typing import TYPE_CHECKING

from sqlalchemy import (
    Boolean,
    DateTime,
    Enum as SAEnum,
    ForeignKey,
    Integer,
    String,
    Text,
)
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.models.base import Base, TimestampMixin
from app.models.enums import MessageDirection, MessageStatus, WhatsAppMessageType

if TYPE_CHECKING:
    from app.models.customer import Customer
    from app.models.rfq import RFQ


class WhatsAppContact(Base, TimestampMixin):
    """A phone number that has messaged the business."""

    __tablename__ = "whatsapp_contacts"

    id: Mapped[int] = mapped_column(primary_key=True)
    #: WhatsApp's own id for the user. This, not the phone number, is the
    #: stable key - a number can be reformatted, the wa_id does not change.
    wa_id: Mapped[str] = mapped_column(String(32), unique=True, index=True, nullable=False)
    phone_number: Mapped[str | None] = mapped_column(String(32), index=True)
    display_name: Mapped[str | None] = mapped_column(String(255))

    #: Linked by a person, never inferred. Matching a phone number to a company
    #: automatically would eventually attach an enquiry to the wrong customer.
    customer_id: Mapped[int | None] = mapped_column(ForeignKey("customers.id"), index=True)
    customer: Mapped["Customer | None"] = relationship()

    #: Blocks a number from creating further enquiries, for spam or abuse.
    is_blocked: Mapped[bool] = mapped_column(Boolean, default=False, nullable=False)

    #: When they last messaged us. WhatsApp only permits a free-form reply
    #: within 24 hours of this, so it decides whether we may answer at all.
    last_inbound_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    last_outbound_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))

    notes: Mapped[str | None] = mapped_column(Text)

    messages: Mapped[list["WhatsAppMessage"]] = relationship(
        back_populates="contact",
        cascade="all, delete-orphan",
        order_by="WhatsAppMessage.id",
    )

    def __repr__(self) -> str:  # pragma: no cover
        return f"<WhatsAppContact {self.wa_id} ({self.display_name})>"


class WhatsAppMessage(Base, TimestampMixin):
    """One message, in either direction."""

    __tablename__ = "whatsapp_messages"

    id: Mapped[int] = mapped_column(primary_key=True)

    #: WhatsApp's message id. Unique, because Meta retries a webhook until it
    #: gets a 200 - without this constraint one enquiry becomes five.
    wa_message_id: Mapped[str | None] = mapped_column(String(128), unique=True, index=True)

    contact_id: Mapped[int] = mapped_column(
        ForeignKey("whatsapp_contacts.id"), index=True, nullable=False
    )
    contact: Mapped["WhatsAppContact"] = relationship(back_populates="messages")

    direction: Mapped[MessageDirection] = mapped_column(
        SAEnum(MessageDirection, native_enum=False, length=16), nullable=False, index=True
    )
    message_type: Mapped[WhatsAppMessageType] = mapped_column(
        SAEnum(WhatsAppMessageType, native_enum=False, length=16),
        default=WhatsAppMessageType.TEXT,
        nullable=False,
    )
    status: Mapped[MessageStatus] = mapped_column(
        SAEnum(MessageStatus, native_enum=False, length=16),
        default=MessageStatus.RECEIVED,
        nullable=False,
    )

    #: The message text exactly as it arrived, or exactly as we sent it.
    body: Mapped[str | None] = mapped_column(Text)
    #: Media identifier and where the downloaded file was stored.
    media_id: Mapped[str | None] = mapped_column(String(128))
    media_mime_type: Mapped[str | None] = mapped_column(String(128))
    stored_path: Mapped[str | None] = mapped_column(String(512))

    #: The enquiry this message produced, when it produced one.
    rfq_id: Mapped[int | None] = mapped_column(ForeignKey("rfqs.id"), index=True)
    rfq: Mapped["RFQ | None"] = relationship()

    #: Set when an outbound message could not be delivered.
    error_message: Mapped[str | None] = mapped_column(Text)
    #: Who pressed send, for a message a person initiated.
    sent_by_id: Mapped[int | None] = mapped_column(ForeignKey("users.id"))

    def __repr__(self) -> str:  # pragma: no cover
        return f"<WhatsAppMessage {self.direction.value} {self.message_type.value}>"
