"""WhatsApp schemas (Module U)."""

from __future__ import annotations

from datetime import datetime

from pydantic import BaseModel, ConfigDict, Field

from app.models.enums import MessageDirection, MessageStatus, WhatsAppMessageType


class WhatsAppMessageResponse(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: int
    wa_message_id: str | None
    direction: MessageDirection
    message_type: WhatsAppMessageType
    status: MessageStatus
    body: str | None
    media_mime_type: str | None
    rfq_id: int | None
    rfq_number: str | None = None
    error_message: str | None
    created_at: datetime


class WhatsAppContactResponse(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: int
    wa_id: str
    phone_number: str | None
    display_name: str | None
    customer_id: int | None
    customer_name: str | None = None
    is_blocked: bool
    last_inbound_at: datetime | None
    last_outbound_at: datetime | None
    #: Whether a free-form reply is currently permitted by WhatsApp.
    can_reply: bool = False
    message_count: int = 0
    notes: str | None = None
    created_at: datetime


class WhatsAppConversation(BaseModel):
    contact: WhatsAppContactResponse
    messages: list[WhatsAppMessageResponse]


class SendMessageRequest(BaseModel):
    body: str = Field(min_length=1, max_length=4000)


class LinkCustomerRequest(BaseModel):
    """Linking a number to a company is a human decision, never inferred."""

    customer_id: int | None = None


class BlockRequest(BaseModel):
    is_blocked: bool
    notes: str | None = None


class WhatsAppStatusResponse(BaseModel):
    """Whether the channel is switched on, and how."""

    enabled: bool
    mode: str
    configured: bool
    webhook_path: str
    session_window_hours: int
    note: str
