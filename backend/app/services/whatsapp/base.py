"""The contract every WhatsApp provider satisfies, plus webhook security.

WHY THE OFFICIAL API AND NOTHING ELSE
-------------------------------------
There are popular libraries (whatsapp-web.js, Baileys and similar) that drive
WhatsApp Web in a headless browser and can automate a normal personal account.
RaiseIQ does not use them, on purpose:

- they breach the WhatsApp Business Terms of Service;
- Meta bans numbers caught doing it, and the banned number would be the one
  every customer already has saved;
- they break whenever WhatsApp Web changes, which is often;
- and a factory's commercial channel cannot rest on an unsupported hack.

So the only live provider here is Meta's official WhatsApp Business Cloud API.
The mock provider makes the whole feature developable and demonstrable without
any Meta account at all.
"""

from __future__ import annotations

import hashlib
import hmac
from dataclasses import dataclass, field
from datetime import datetime, timezone
from typing import Any, Protocol


@dataclass(frozen=True)
class InboundMessage:
    """One message from a customer, normalised out of Meta's payload shape."""

    wa_message_id: str
    wa_id: str
    from_number: str
    message_type: str
    timestamp: datetime
    text: str | None = None
    media_id: str | None = None
    media_mime_type: str | None = None
    caption: str | None = None
    display_name: str | None = None


@dataclass
class SendResult:
    """What happened when we tried to send."""

    success: bool
    wa_message_id: str | None = None
    error: str | None = None


@dataclass
class MediaDownload:
    content: bytes
    mime_type: str
    filename: str


class WhatsAppProvider(Protocol):
    """What any WhatsApp transport must implement."""

    name: str

    def send_text(self, to: str, body: str) -> SendResult:
        """Send a plain text message."""
        ...

    def download_media(self, media_id: str) -> MediaDownload | None:
        """Fetch a media file the customer sent."""
        ...


# ---------------------------------------------------------------------------
# Webhook security
# ---------------------------------------------------------------------------

def verify_signature(payload: bytes, header: str | None, app_secret: str) -> bool:
    """Check Meta's ``X-Hub-Signature-256`` header against the raw body.

    This is the single most important function in the WhatsApp module. The
    webhook URL is public, so without it anyone who discovers the address could
    post fabricated customer enquiries straight into the business - complete
    with a phone number of their choosing.

    Two details that matter:

    - The hash must be computed over the **raw request body**, byte for byte.
      Re-serialising the parsed JSON changes whitespace and key order, and the
      signature will never match.
    - The comparison uses ``hmac.compare_digest``, which takes the same time
      whatever the input. A normal ``==`` returns faster the earlier it finds a
      difference, which leaks the correct signature one character at a time.
    """
    if not header or not app_secret:
        return False

    prefix = "sha256="
    if not header.startswith(prefix):
        return False

    expected = hmac.new(
        app_secret.encode("utf-8"), payload, hashlib.sha256
    ).hexdigest()
    return hmac.compare_digest(expected, header[len(prefix):])


def verify_subscription(
    mode: str | None, token: str | None, expected_token: str | None
) -> bool:
    """Check Meta's one-off subscription handshake.

    When the callback URL is saved in the Meta dashboard, Meta sends a GET with
    a token it expects to be echoed back. Compared in constant time for the
    same reason as above.
    """
    if mode != "subscribe" or not token or not expected_token:
        return False
    return hmac.compare_digest(token, expected_token)


# ---------------------------------------------------------------------------
# Payload parsing
# ---------------------------------------------------------------------------

#: Message types RaiseIQ can act on. Anything else gets a polite reply asking
#: for text, rather than being silently dropped.
SUPPORTED_TYPES = {"text", "image", "document"}


def parse_webhook(payload: dict[str, Any]) -> list[InboundMessage]:
    """Pull messages out of Meta's nested webhook envelope.

    The shape is ``entry[] -> changes[] -> value -> messages[]``, with sender
    names in a parallel ``contacts[]`` array keyed by ``wa_id``.

    Written defensively throughout: this parses input from the public internet,
    and a malformed payload must produce an empty list, never an exception. A
    crash here would make Meta retry the same bad payload indefinitely.
    """
    messages: list[InboundMessage] = []

    for entry in payload.get("entry") or []:
        for change in entry.get("changes") or []:
            value = change.get("value") or {}

            # Names arrive separately from messages; index them first.
            names: dict[str, str] = {}
            for contact in value.get("contacts") or []:
                wa_id = contact.get("wa_id")
                name = (contact.get("profile") or {}).get("name")
                if wa_id and name:
                    names[wa_id] = name

            for raw in value.get("messages") or []:
                parsed = _parse_message(raw, names)
                if parsed is not None:
                    messages.append(parsed)

    return messages


def _parse_message(raw: dict[str, Any], names: dict[str, str]) -> InboundMessage | None:
    wa_message_id = raw.get("id")
    sender = raw.get("from")
    if not wa_message_id or not sender:
        return None

    message_type = raw.get("type") or "unsupported"

    try:
        timestamp = datetime.fromtimestamp(int(raw.get("timestamp", 0)), tz=timezone.utc)
    except (TypeError, ValueError):
        timestamp = datetime.now(timezone.utc)

    text: str | None = None
    media_id: str | None = None
    mime_type: str | None = None
    caption: str | None = None

    if message_type == "text":
        text = (raw.get("text") or {}).get("body")
    elif message_type in {"image", "document", "audio", "video"}:
        media = raw.get(message_type) or {}
        media_id = media.get("id")
        mime_type = media.get("mime_type")
        caption = media.get("caption")
        text = caption

    return InboundMessage(
        wa_message_id=wa_message_id,
        wa_id=sender,
        from_number=sender,
        message_type=message_type,
        timestamp=timestamp,
        text=text,
        media_id=media_id,
        media_mime_type=mime_type,
        caption=caption,
        display_name=names.get(sender),
    )


def parse_statuses(payload: dict[str, Any]) -> list[dict[str, str]]:
    """Pull delivery receipts (sent / delivered / read / failed) out of a payload."""
    statuses: list[dict[str, str]] = []
    for entry in payload.get("entry") or []:
        for change in entry.get("changes") or []:
            for status in (change.get("value") or {}).get("statuses") or []:
                if status.get("id") and status.get("status"):
                    statuses.append(
                        {"wa_message_id": status["id"], "status": status["status"]}
                    )
    return statuses
