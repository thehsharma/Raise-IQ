"""WhatsApp webhook and inbox endpoints (Module U)."""

from __future__ import annotations

import logging

from fastapi import APIRouter, Depends, Query, Request, Response
from fastapi.responses import PlainTextResponse
from sqlalchemy import func, select
from sqlalchemy.orm import selectinload

from app.api.deps import CurrentUser, DbSession, require_roles
from app.core.config import get_settings
from app.core.errors import InvalidInputError, NotFoundError
from app.models import (
    AuditAction,
    Customer,
    MessageStatus,
    RFQ,
    UserRole,
    WhatsAppContact,
    WhatsAppMessage,
)
from app.schemas.whatsapp import (
    BlockRequest,
    LinkCustomerRequest,
    SendMessageRequest,
    WhatsAppContactResponse,
    WhatsAppConversation,
    WhatsAppMessageResponse,
    WhatsAppStatusResponse,
)
from app.services import audit
from app.services.whatsapp import parse_statuses, parse_webhook, verify_signature, verify_subscription
from app.services.whatsapp.inbound import handle_inbound, send_text, within_session_window

logger = logging.getLogger("raiseiq.whatsapp")

router = APIRouter(prefix="/whatsapp", tags=["whatsapp"])

INBOX_ROLES = (UserRole.SALES, UserRole.COSTING, UserRole.ADMIN)


# ---------------------------------------------------------------------------
# Webhook - called by Meta, not by our frontend. No authentication header;
# authenticity is proved by the signature instead.
# ---------------------------------------------------------------------------

@router.get(
    "/webhook",
    include_in_schema=False,
    response_class=PlainTextResponse,
    summary="Meta webhook verification handshake",
)
def verify_webhook(
    hub_mode: str | None = Query(default=None, alias="hub.mode"),
    hub_token: str | None = Query(default=None, alias="hub.verify_token"),
    hub_challenge: str | None = Query(default=None, alias="hub.challenge"),
) -> Response:
    """Echo Meta's challenge back, once, when the callback URL is saved.

    Meta calls this when the webhook is configured in the app dashboard. If the
    token does not match we return 403 and Meta refuses to save the URL - which
    is the correct outcome, because it means someone else is trying to point
    their app at our endpoint.
    """
    settings = get_settings()
    if verify_subscription(hub_mode, hub_token, settings.whatsapp_verify_token):
        return PlainTextResponse(content=hub_challenge or "", status_code=200)

    logger.warning("Rejected WhatsApp webhook verification: token mismatch")
    return PlainTextResponse(content="Verification failed", status_code=403)


@router.post(
    "/webhook",
    include_in_schema=False,
    summary="Inbound WhatsApp messages from Meta",
)
async def receive_webhook(request: Request, db: DbSession) -> Response:
    """Receive messages from customers.

    Three things about this endpoint are deliberate:

    1. **The signature is checked against the raw body**, before any parsing.
       Re-serialising the JSON would change byte order and the signature would
       never match. Without this check, the public URL would let anyone inject
       fabricated enquiries.
    2. **A failure returns 500 on purpose.** Meta retries until it gets a 200,
       and every message carries an id we deduplicate on, so a retry is safe
       and a lost enquiry is not.
    3. **Delivery receipts are handled separately** from messages; Meta sends
       both through the same URL.
    """
    settings = get_settings()
    raw_body = await request.body()

    if not settings.whatsapp_enabled:
        # Answer 200 so Meta does not retry a channel we have switched off.
        logger.info("WhatsApp webhook called while the channel is disabled")
        return Response(status_code=200)

    # In mock mode there is no app secret to sign with, so the check is skipped
    # for local development. Live mode always verifies - and the settings
    # validator refuses to start in production without a secret.
    if settings.whatsapp_mode.value == "live":
        signature = request.headers.get("X-Hub-Signature-256")
        if not verify_signature(raw_body, signature, settings.whatsapp_app_secret or ""):
            logger.warning("Rejected WhatsApp webhook: invalid signature")
            return Response(status_code=403)

    try:
        payload = await request.json()
    except Exception:  # noqa: BLE001 - malformed JSON is not retryable
        logger.warning("Rejected WhatsApp webhook: body was not valid JSON")
        return Response(status_code=400)

    try:
        for message in parse_webhook(payload):
            handle_inbound(db, message)

        for update in parse_statuses(payload):
            _apply_status(db, update)

        db.commit()
    except Exception:
        # Roll back and let Meta retry. Deduplication makes that safe.
        db.rollback()
        logger.exception("Failed to process WhatsApp webhook; asking Meta to retry")
        return Response(status_code=500)

    return Response(status_code=200)


def _apply_status(db, update: dict[str, str]) -> None:
    """Record a delivery receipt against the message it refers to."""
    message = db.scalar(
        select(WhatsAppMessage).where(
            WhatsAppMessage.wa_message_id == update["wa_message_id"]
        )
    )
    if message is None:
        return
    try:
        message.status = MessageStatus(update["status"])
    except ValueError:
        logger.info("Unknown WhatsApp status %r", update["status"])


# ---------------------------------------------------------------------------
# Inbox - used by staff through the web UI
# ---------------------------------------------------------------------------

def _contact_response(db, contact: WhatsAppContact) -> WhatsAppContactResponse:
    count = db.scalar(
        select(func.count())
        .select_from(WhatsAppMessage)
        .where(WhatsAppMessage.contact_id == contact.id)
    ) or 0
    return WhatsAppContactResponse(
        id=contact.id,
        wa_id=contact.wa_id,
        phone_number=contact.phone_number,
        display_name=contact.display_name,
        customer_id=contact.customer_id,
        customer_name=contact.customer.company_name if contact.customer else None,
        is_blocked=contact.is_blocked,
        last_inbound_at=contact.last_inbound_at,
        last_outbound_at=contact.last_outbound_at,
        can_reply=within_session_window(contact),
        message_count=count,
        notes=contact.notes,
        created_at=contact.created_at,
    )


def _message_response(db, message: WhatsAppMessage) -> WhatsAppMessageResponse:
    rfq = db.get(RFQ, message.rfq_id) if message.rfq_id else None
    return WhatsAppMessageResponse(
        id=message.id,
        wa_message_id=message.wa_message_id,
        direction=message.direction,
        message_type=message.message_type,
        status=message.status,
        body=message.body,
        media_mime_type=message.media_mime_type,
        rfq_id=message.rfq_id,
        rfq_number=rfq.rfq_number if rfq else None,
        error_message=message.error_message,
        created_at=message.created_at,
    )


@router.get("/status", response_model=WhatsAppStatusResponse, summary="Channel status")
def channel_status(_user: CurrentUser) -> WhatsAppStatusResponse:
    """Whether the WhatsApp channel is on, and whether it is fully configured."""
    settings = get_settings()
    configured = bool(
        settings.whatsapp_access_token
        and settings.whatsapp_phone_number_id
        and settings.whatsapp_app_secret
    )
    if not settings.whatsapp_enabled:
        note = "The WhatsApp channel is switched off. Set RAISEIQ_WHATSAPP_ENABLED=true to use it."
    elif settings.whatsapp_mode.value == "mock":
        note = (
            "Offline mode. Messages are recorded but nothing is sent to WhatsApp, "
            "so the whole flow can be demonstrated without a Meta account."
        )
    elif configured:
        note = "Connected to the WhatsApp Business Cloud API."
    else:
        note = "Live mode selected but credentials are incomplete. See docs/whatsapp-setup.md."

    return WhatsAppStatusResponse(
        enabled=settings.whatsapp_enabled,
        mode=settings.whatsapp_mode.value,
        configured=configured,
        webhook_path=f"{settings.api_v1_prefix}/whatsapp/webhook",
        session_window_hours=settings.whatsapp_session_window_hours,
        note=note,
    )


@router.get(
    "/contacts",
    response_model=list[WhatsAppContactResponse],
    summary="List WhatsApp conversations",
)
def list_contacts(db: DbSession, _user: CurrentUser) -> list[WhatsAppContactResponse]:
    contacts = db.scalars(
        select(WhatsAppContact)
        .options(selectinload(WhatsAppContact.customer))
        .order_by(WhatsAppContact.last_inbound_at.desc().nullslast())
    )
    return [_contact_response(db, contact) for contact in contacts]


@router.get(
    "/contacts/{contact_id}",
    response_model=WhatsAppConversation,
    summary="One conversation, with its full message history",
)
def get_conversation(contact_id: int, db: DbSession, _user: CurrentUser) -> WhatsAppConversation:
    contact = db.scalar(
        select(WhatsAppContact)
        .where(WhatsAppContact.id == contact_id)
        .options(selectinload(WhatsAppContact.messages), selectinload(WhatsAppContact.customer))
    )
    if contact is None:
        raise NotFoundError(f"No WhatsApp contact with id {contact_id}.")

    return WhatsAppConversation(
        contact=_contact_response(db, contact),
        messages=[_message_response(db, m) for m in contact.messages],
    )


@router.post(
    "/contacts/{contact_id}/send",
    response_model=WhatsAppMessageResponse,
    summary="Send a message to a customer",
    dependencies=[Depends(require_roles(*INBOX_ROLES))],
)
def send_message(
    contact_id: int, payload: SendMessageRequest, db: DbSession, actor: CurrentUser
) -> WhatsAppMessageResponse:
    """Send a WhatsApp message, typed by a person.

    There is no endpoint anywhere that sends a price automatically. Commercial
    figures reach a customer through an approved quotation, not through a bot.
    """
    contact = db.get(WhatsAppContact, contact_id)
    if contact is None:
        raise NotFoundError(f"No WhatsApp contact with id {contact_id}.")
    if contact.is_blocked:
        raise InvalidInputError("This contact is blocked. Unblock them before messaging.")

    message = send_text(db, contact, payload.body, user=actor)
    db.commit()
    db.refresh(message)

    if message.status is MessageStatus.FAILED:
        raise InvalidInputError(message.error_message or "The message could not be sent.")
    return _message_response(db, message)


@router.patch(
    "/contacts/{contact_id}/customer",
    response_model=WhatsAppContactResponse,
    summary="Link this number to a customer",
    dependencies=[Depends(require_roles(*INBOX_ROLES))],
)
def link_customer(
    contact_id: int, payload: LinkCustomerRequest, db: DbSession, actor: CurrentUser
) -> WhatsAppContactResponse:
    """Attach a phone number to a customer record.

    Done by a person on purpose. Matching numbers to companies automatically
    would eventually file an enquiry against the wrong customer, and nobody
    would notice until the invoice.
    """
    contact = db.get(WhatsAppContact, contact_id)
    if contact is None:
        raise NotFoundError(f"No WhatsApp contact with id {contact_id}.")

    if payload.customer_id is not None and db.get(Customer, payload.customer_id) is None:
        raise NotFoundError(f"No customer with id {payload.customer_id}.")

    previous = contact.customer_id
    contact.customer_id = payload.customer_id
    audit.record(
        db, action=AuditAction.UPDATE, entity_type="whatsapp_contact", entity_id=contact.id,
        user=actor, field_name="customer_id", old_value=previous,
        new_value=payload.customer_id, summary="Linked WhatsApp number to a customer",
    )
    db.commit()
    db.refresh(contact)
    return _contact_response(db, contact)


@router.patch(
    "/contacts/{contact_id}/block",
    response_model=WhatsAppContactResponse,
    summary="Block or unblock a number",
    dependencies=[Depends(require_roles(*INBOX_ROLES))],
)
def set_blocked(
    contact_id: int, payload: BlockRequest, db: DbSession, actor: CurrentUser
) -> WhatsAppContactResponse:
    """Stop a number from creating further enquiries.

    Messages are still stored, so the record stays complete - they simply stop
    producing enquiries and replies.
    """
    contact = db.get(WhatsAppContact, contact_id)
    if contact is None:
        raise NotFoundError(f"No WhatsApp contact with id {contact_id}.")

    contact.is_blocked = payload.is_blocked
    if payload.notes:
        contact.notes = payload.notes
    audit.record(
        db, action=AuditAction.UPDATE, entity_type="whatsapp_contact", entity_id=contact.id,
        user=actor, field_name="is_blocked", new_value=payload.is_blocked,
        summary=("Blocked" if payload.is_blocked else "Unblocked") + " WhatsApp contact",
    )
    db.commit()
    db.refresh(contact)
    return _contact_response(db, contact)
