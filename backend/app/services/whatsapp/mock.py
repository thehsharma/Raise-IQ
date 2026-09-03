"""Offline WhatsApp provider.

Sends nothing. Every outbound message is recorded so the conversation can be
read back in the UI and asserted on in tests.

This is what makes the WhatsApp feature developable at all: a Meta Business
account needs a verified business, a phone number that cannot also be used on
the normal WhatsApp app, and a review process. None of that should stand
between a developer and a working feature, and none of it should be required to
demonstrate the product.
"""

from __future__ import annotations

import itertools

from app.services.whatsapp.base import MediaDownload, SendResult


class MockWhatsAppProvider:
    """Pretends to send, and always succeeds."""

    name = "mock"

    def __init__(self) -> None:
        self._counter = itertools.count(1)
        #: Kept in memory as well as the database so a test can assert on what
        #: was sent without a query.
        self.sent: list[tuple[str, str]] = []

    def send_text(self, to: str, body: str) -> SendResult:
        self.sent.append((to, body))
        return SendResult(success=True, wa_message_id=f"mock.wamid.{next(self._counter)}")

    def download_media(self, media_id: str) -> MediaDownload | None:
        """No media exists offline.

        Returning ``None`` rather than raising means the inbound handler takes
        its normal "could not read this attachment" path, which is exactly what
        a real failed download should also do.
        """
        return None
