"""Turning a WhatsApp message into an enquiry (Module U).

THE RULE THIS MODULE EXISTS TO ENFORCE
--------------------------------------
**The bot never quotes a price.**

It acknowledges the enquiry, tells the customer what it understood, says what
is missing, and hands over to a person. It does not cost the job, it does not
name a rate, and it does not commit to a delivery date.

That is not a limitation to be lifted later - it is the same rule as everywhere
else in RaiseIQ, applied to the channel where it matters most. A number sent
over WhatsApp reads as a commitment from the company, it arrives with no
context, and it cannot be taken back. Every commercial figure still goes out
through a quotation a named person approved.
"""

from __future__ import annotations

import logging
from datetime import datetime, timedelta, timezone

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.core.config import get_settings
from app.models import (
    AuditAction,
    MessageDirection,
    MessageStatus,
    RFQ,
    RFQSource,
    User,
    WhatsAppContact,
    WhatsAppMessage,
    WhatsAppMessageType,
)
from app.services import audit, files, rfq_service
from app.services.whatsapp import get_whatsapp_provider
from app.services.whatsapp.base import InboundMessage

logger = logging.getLogger("raiseiq.whatsapp")

#: Enquiry text shorter than this is treated as chit-chat ("hi", "ok") rather
#: than a specification, and gets a prompt instead of an empty enquiry.
MIN_ENQUIRY_CHARACTERS = 15

GREETINGS = {
    "hi", "hii", "hello", "hey", "namaste", "gm", "good morning",
    "good afternoon", "good evening", "ok", "okay", "thanks", "thank you", "ty",
}


def handle_inbound(db: Session, message: InboundMessage) -> WhatsAppMessage | None:
    """Process one inbound message. Returns the stored record, or None if ignored.

    Safe to call twice with the same message: Meta retries a webhook until it
    receives a 200, so without the duplicate check below one customer enquiry
    would become several.
    """
    existing = db.scalar(
        select(WhatsAppMessage).where(
            WhatsAppMessage.wa_message_id == message.wa_message_id
        )
    )
    if existing is not None:
        logger.info("Ignoring duplicate WhatsApp message %s", message.wa_message_id)
        return existing

    contact = _get_or_create_contact(db, message)

    stored = WhatsAppMessage(
        wa_message_id=message.wa_message_id,
        contact_id=contact.id,
        direction=MessageDirection.INBOUND,
        message_type=_message_type(message.message_type),
        status=MessageStatus.RECEIVED,
        body=message.text,
        media_id=message.media_id,
        media_mime_type=message.media_mime_type,
    )
    db.add(stored)
    contact.last_inbound_at = message.timestamp
    db.flush()

    if contact.is_blocked:
        logger.info("Message from blocked contact %s stored but not acted on", contact.wa_id)
        return stored

    reply = _process(db, contact, stored, message)
    if reply:
        send_text(db, contact, reply, user=None, is_automatic=True)

    db.flush()
    return stored


def _process(
    db: Session,
    contact: WhatsAppContact,
    stored: WhatsAppMessage,
    message: InboundMessage,
) -> str | None:
    """Decide what this message is, and what to do about it."""
    text = (message.text or "").strip()

    # A greeting is not an enquiry. Answering it with an empty RFQ would fill
    # the review queue with nothing.
    if text and text.lower().strip(" .!?") in GREETINGS:
        return _greeting_reply()

    if message.message_type in {"image", "document"}:
        return _handle_media(db, contact, stored, message)

    if message.message_type != "text":
        return (
            "Sorry - RaiseIQ can read text, photos, PDFs and spreadsheets. "
            "Please send your enquiry in one of those formats, or call the office."
        )

    if len(text) < MIN_ENQUIRY_CHARACTERS:
        return _prompt_for_details()

    return _create_enquiry(db, contact, stored, raw_text=text, source=RFQSource.WHATSAPP)


def _handle_media(
    db: Session,
    contact: WhatsAppContact,
    stored: WhatsAppMessage,
    message: InboundMessage,
) -> str:
    """Download an attachment, store it, and create the enquiry from it."""
    provider = get_whatsapp_provider()
    download = provider.download_media(message.media_id) if message.media_id else None

    if download is None:
        # Still create the enquiry if there was a caption to work with - the
        # attachment failing should not lose the customer's words.
        if message.caption and len(message.caption) >= MIN_ENQUIRY_CHARACTERS:
            return _create_enquiry(
                db, contact, stored, raw_text=message.caption, source=RFQSource.WHATSAPP
            )
        return (
            "We received your attachment but could not open it. "
            "Please resend it, or type the details as a message."
        )

    try:
        saved = files.store_upload(download.filename, download.content)
    except Exception as exc:  # noqa: BLE001 - a bad attachment must not 500
        logger.warning("Could not store WhatsApp media: %s", exc)
        return (
            "We received your file but could not process it. "
            "Please send a PDF, photo or spreadsheet, or type the details instead."
        )

    stored.stored_path = saved.stored_path

    # A photo has no text layer. Say so plainly rather than creating an empty
    # enquiry the office has to chase.
    combined = "\n".join(part for part in (message.caption, saved.extracted_text) if part)
    if not combined.strip():
        _create_enquiry(
            db, contact, stored,
            raw_text=message.caption or f"[{message.message_type} attachment received]",
            source=_source_for(message.message_type),
            stored_path=saved.stored_path,
            filename=saved.original_filename,
            skip_extraction=True,
        )
        return (
            f"Thank you - we have received your {message.message_type} and logged it as "
            f"enquiry {_latest_rfq_number(db, stored)}.\n\n"
            "We could not read text directly from it, so our team will open it manually. "
            "If it is urgent, you can also type the grade, size, length and quantity here."
        )

    return _create_enquiry(
        db, contact, stored,
        raw_text=combined,
        source=_source_for(message.message_type),
        stored_path=saved.stored_path,
        filename=saved.original_filename,
    )


def _create_enquiry(
    db: Session,
    contact: WhatsAppContact,
    stored: WhatsAppMessage,
    *,
    raw_text: str,
    source: RFQSource,
    stored_path: str | None = None,
    filename: str | None = None,
    skip_extraction: bool = False,
) -> str:
    """Create the RFQ, run extraction, and compose the acknowledgement."""
    rfq = rfq_service.create_rfq(
        db,
        customer_id=contact.customer_id,
        source_type=source,
        raw_text=raw_text,
        user=None,
        source_filename=filename,
        stored_path=stored_path,
    )
    stored.rfq_id = rfq.id
    db.flush()

    audit.record(
        db, action=AuditAction.WHATSAPP_INBOUND, entity_type="rfq", entity_id=rfq.id,
        user=None,
        summary=f"Enquiry received on WhatsApp from {contact.display_name or contact.wa_id}",
    )

    if skip_extraction:
        return ""

    try:
        rfq_service.run_extraction(db, rfq, user=None)
    except Exception as exc:  # noqa: BLE001 - extraction must never lose the enquiry
        logger.warning("Extraction failed for WhatsApp enquiry %s: %s", rfq.rfq_number, exc)
        return (
            f"Thank you - your enquiry is logged as {rfq.rfq_number}. "
            "Our team will review it and come back to you with a quotation."
        )

    return _acknowledgement(db, rfq)


def _acknowledgement(db: Session, rfq: RFQ) -> str:
    """Tell the customer what we understood, and what is still needed.

    Read from the EXTRACTION, not from the RFQ line.

    That distinction matters. Unreviewed AI output is deliberately never
    written to the specification the engines work from - a person confirms it
    first. But echoing what the AI read back to the customer is the single best
    use of it: they are the one person who knows whether it is right, and this
    is the cheapest possible moment to catch a misreading.

    Note what this message still does not contain: a price, a rate, a lead time
    or any commitment.
    """
    db.refresh(rfq)
    extraction = max(rfq.extractions, key=lambda e: e.id) if rfq.extractions else None

    lines = [f"Thank you. Your enquiry is logged as *{rfq.rfq_number}*.", ""]

    if extraction is not None:
        values = {
            field.field_name: field.extracted_value
            for field in extraction.fields
            if field.extracted_value
        }

        understood = [
            ("Material", values.get("material_grade")),
            ("Shape", (values.get("shape") or "").title() or None),
            ("Size", _size_text(values)),
            ("Length", _length_text(values.get("length_mm"))),
            ("Tolerance", values.get("tolerance")),
            ("Quantity", _quantity_text(values)),
            ("Finish", values.get("surface_finish")),
            ("Delivery to", values.get("delivery_location")),
        ]
        found = [f"\u2022 {label}: {value}" for label, value in understood if value]
        if found:
            lines.append("This is what we understood:")
            lines.extend(found)
            lines.append("")

    missing = (extraction.missing_fields or "").split("\n") if extraction else []
    missing = [field.replace("_", " ").replace(" mm", "") for field in missing if field]

    if missing:
        lines.append("To quote accurately we still need:")
        lines.extend(f"\u2022 {field}" for field in missing)
        lines.append("")

    lines.append(
        "Please confirm or correct anything above. Our team will review this and "
        "send you a formal quotation."
    )
    return "\n".join(lines)


def _size_text(values: dict[str, str]) -> str | None:
    """Describe the cross-section the way its shape calls for."""
    shape = values.get("shape")
    if shape == "round" and values.get("diameter_mm"):
        return f"{_trim(values['diameter_mm'])} mm dia"
    if shape == "hex" and values.get("across_flats_mm"):
        return f"{_trim(values['across_flats_mm'])} mm A/F"
    if shape == "flat" and values.get("width_mm") and values.get("thickness_mm"):
        return f"{_trim(values['width_mm'])} x {_trim(values['thickness_mm'])} mm"
    for key in ("diameter_mm", "across_flats_mm", "width_mm"):
        if values.get(key):
            return f"{_trim(values[key])} mm"
    return None


def _length_text(raw: str | None) -> str | None:
    return f"{_trim(raw)} mm" if raw else None


def _quantity_text(values: dict[str, str]) -> str | None:
    quantity = values.get("quantity")
    if not quantity:
        return None
    unit = values.get("quantity_unit") or ""
    return f"{_trim(quantity)} {unit}".strip()


def _trim(raw: str) -> str:
    """Show 28 rather than 28.0 - a customer reads the first and not the second."""
    try:
        number = float(raw)
    except (TypeError, ValueError):
        return str(raw)
    return f"{number:g}"


def _greeting_reply() -> str:
    return (
        "Hello! Send us your bright bar requirement and we will log it straight away.\n\n"
        "Helpful details: material grade, shape, size, length, tolerance and quantity.\n\n"
        "_Example: EN8 round bar 28mm dia x 3 mtr, h9, 5 MT_"
    )


def _prompt_for_details() -> str:
    return (
        "Thanks for your message. Could you send a few more details so we can log "
        "the enquiry?\n\n"
        "• Material grade (e.g. EN8, EN19, SS304)\n"
        "• Shape (round, square, hex, flat)\n"
        "• Size and length\n"
        "• Tolerance, if specified\n"
        "• Quantity\n\n"
        "You can also send a PDF or photo of your enquiry."
    )


def _latest_rfq_number(db: Session, stored: WhatsAppMessage) -> str:
    rfq = db.get(RFQ, stored.rfq_id) if stored.rfq_id else None
    return rfq.rfq_number if rfq else "your enquiry"


def _source_for(message_type: str) -> RFQSource:
    return {
        "image": RFQSource.IMAGE,
        "document": RFQSource.PDF,
    }.get(message_type, RFQSource.WHATSAPP)


def _message_type(raw: str) -> WhatsAppMessageType:
    try:
        return WhatsAppMessageType(raw)
    except ValueError:
        return WhatsAppMessageType.UNSUPPORTED


def _get_or_create_contact(db: Session, message: InboundMessage) -> WhatsAppContact:
    contact = db.scalar(
        select(WhatsAppContact).where(WhatsAppContact.wa_id == message.wa_id)
    )
    if contact is None:
        contact = WhatsAppContact(
            wa_id=message.wa_id,
            phone_number=message.from_number,
            display_name=message.display_name,
        )
        db.add(contact)
        db.flush()
    elif message.display_name and contact.display_name != message.display_name:
        contact.display_name = message.display_name
    return contact


# ---------------------------------------------------------------------------
# Outbound
# ---------------------------------------------------------------------------

def within_session_window(contact: WhatsAppContact) -> bool:
    """Whether WhatsApp still allows a free-form reply to this contact.

    Meta only permits an unprompted free-form message within 24 hours of the
    customer's last one. Outside that window an approved template is required.
    Checking here gives the user a clear explanation instead of an opaque error
    code from Meta.
    """
    if contact.last_inbound_at is None:
        return False
    window = timedelta(hours=get_settings().whatsapp_session_window_hours)
    last = contact.last_inbound_at
    if last.tzinfo is None:
        last = last.replace(tzinfo=timezone.utc)
    return datetime.now(timezone.utc) - last <= window


def send_text(
    db: Session,
    contact: WhatsAppContact,
    body: str,
    *,
    user: User | None,
    is_automatic: bool = False,
) -> WhatsAppMessage:
    """Send a message and record it, whether or not it succeeds.

    A failed send is stored too. Silently dropping it would leave a member of
    staff believing the customer was told something they never received.
    """
    if not body.strip():
        raise ValueError("Refusing to send an empty WhatsApp message.")

    provider = get_whatsapp_provider()
    record = WhatsAppMessage(
        contact_id=contact.id,
        direction=MessageDirection.OUTBOUND,
        message_type=WhatsAppMessageType.TEXT,
        body=body,
        sent_by_id=user.id if user else None,
    )

    if not within_session_window(contact):
        record.status = MessageStatus.FAILED
        record.error_message = (
            "Outside WhatsApp's 24-hour reply window. An approved message "
            "template is required to message this customer again."
        )
        db.add(record)
        db.flush()
        return record

    result = provider.send_text(contact.phone_number or contact.wa_id, body)
    record.wa_message_id = result.wa_message_id
    record.status = MessageStatus.SENT if result.success else MessageStatus.FAILED
    record.error_message = result.error
    db.add(record)

    if result.success:
        contact.last_outbound_at = datetime.now(timezone.utc)

    audit.record(
        db, action=AuditAction.WHATSAPP_OUTBOUND, entity_type="whatsapp_contact",
        entity_id=contact.id, user=user,
        summary=("Automatic reply" if is_automatic else "Manual message")
        + (" sent" if result.success else f" FAILED: {result.error}"),
    )
    db.flush()
    return record
