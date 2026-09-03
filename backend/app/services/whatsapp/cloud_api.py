"""Meta WhatsApp Business Cloud API provider.

Talks to `https://graph.facebook.com/<version>/<phone_number_id>/messages`.

Every failure is converted into a ``SendResult`` with a readable message rather
than an exception. A WhatsApp outage must never take down enquiry intake - the
enquiry is already saved by the time we try to reply, so a failed reply is a
notification problem, not a data-loss one.
"""

from __future__ import annotations

import logging
from urllib.parse import urlparse

import httpx

from app.core.config import get_settings
from app.core.errors import ConfigurationError
from app.services.whatsapp.base import MediaDownload, SendResult

logger = logging.getLogger("raiseiq.whatsapp")

GRAPH_HOST = "https://graph.facebook.com"

#: Refuse to download anything larger than this. Meta caps media well below it,
#: but the limit is ours to enforce - the response is remote input.
MAX_MEDIA_BYTES = 25 * 1024 * 1024

#: Media URLs Meta hands back must be on its own domains. Following an
#: arbitrary URL returned by an API is how a server-side request forgery
#: starts.
ALLOWED_MEDIA_HOSTS = ("fbcdn.net", "facebook.com", "whatsapp.net")


class CloudAPIProvider:
    """The official Meta transport."""

    name = "whatsapp-cloud-api"

    def __init__(self) -> None:
        settings = get_settings()
        missing = [
            name
            for name, value in (
                ("RAISEIQ_WHATSAPP_ACCESS_TOKEN", settings.whatsapp_access_token),
                ("RAISEIQ_WHATSAPP_PHONE_NUMBER_ID", settings.whatsapp_phone_number_id),
            )
            if not value
        ]
        if missing:
            raise ConfigurationError(
                "Live WhatsApp mode is selected but not configured. Missing: "
                + ", ".join(missing)
                + ". Set them, or switch RAISEIQ_WHATSAPP_MODE back to 'mock'."
            )

        self._token = settings.whatsapp_access_token
        self._phone_number_id = settings.whatsapp_phone_number_id
        self._version = settings.whatsapp_api_version
        self._base = f"{GRAPH_HOST}/{self._version}"

    @property
    def _headers(self) -> dict[str, str]:
        return {"Authorization": f"Bearer {self._token}"}

    def send_text(self, to: str, body: str) -> SendResult:
        """Send a plain text message to a customer."""
        try:
            response = httpx.post(
                f"{self._base}/{self._phone_number_id}/messages",
                headers=self._headers,
                json={
                    "messaging_product": "whatsapp",
                    "recipient_type": "individual",
                    "to": to,
                    "type": "text",
                    "text": {"preview_url": False, "body": body},
                },
                timeout=20.0,
            )
        except httpx.HTTPError as exc:
            logger.warning("WhatsApp send failed to reach Meta: %s", exc)
            return SendResult(success=False, error="Could not reach WhatsApp. Not sent.")

        if response.status_code >= 400:
            return SendResult(success=False, error=self._explain(response))

        payload = response.json()
        wa_message_id = (payload.get("messages") or [{}])[0].get("id")
        return SendResult(success=True, wa_message_id=wa_message_id)

    def download_media(self, media_id: str) -> MediaDownload | None:
        """Fetch a photo or document a customer sent.

        Two steps, as Meta requires: ask for a URL, then download it. The URL
        expires after about five minutes, so it cannot be stored and reused.
        """
        try:
            lookup = httpx.get(
                f"{self._base}/{media_id}", headers=self._headers, timeout=20.0
            )
            if lookup.status_code >= 400:
                logger.warning("WhatsApp media lookup failed: %s", self._explain(lookup))
                return None

            info = lookup.json()
            url = info.get("url")
            if not url or not self._is_allowed_media_url(url):
                logger.warning("Refusing to download media from unexpected host: %r", url)
                return None

            download = httpx.get(url, headers=self._headers, timeout=60.0)
            if download.status_code >= 400:
                logger.warning("WhatsApp media download failed: %s", download.status_code)
                return None

            content = download.content
            if len(content) > MAX_MEDIA_BYTES:
                logger.warning("WhatsApp media too large: %s bytes", len(content))
                return None

        except httpx.HTTPError as exc:
            logger.warning("WhatsApp media download error: %s", exc)
            return None

        mime_type = info.get("mime_type") or "application/octet-stream"
        return MediaDownload(
            content=content,
            mime_type=mime_type,
            filename=f"whatsapp-{media_id}{_extension_for(mime_type)}",
        )

    @staticmethod
    def _is_allowed_media_url(url: str) -> bool:
        """Only follow URLs on Meta's own domains."""
        host = (urlparse(url).hostname or "").lower()
        return any(host == allowed or host.endswith(f".{allowed}")
                   for allowed in ALLOWED_MEDIA_HOSTS)

    @staticmethod
    def _explain(response: httpx.Response) -> str:
        """Turn Meta's error body into something a user can act on."""
        try:
            error = response.json().get("error", {})
        except ValueError:
            return f"WhatsApp returned HTTP {response.status_code}."

        code = error.get("code")
        message = error.get("message", "Unknown error")

        if code == 190:
            return "The WhatsApp access token is invalid or expired. Renew it in the Meta dashboard."
        if code == 131047:
            return (
                "The customer has not messaged in the last 24 hours, so a free-form "
                "reply is not allowed. An approved message template is required."
            )
        if code == 131026:
            return "That number cannot receive WhatsApp messages."
        if code == 4 or code == 80007:
            return "WhatsApp rate limit reached. Try again shortly."
        return f"WhatsApp rejected the message: {message}"


def _extension_for(mime_type: str) -> str:
    return {
        "image/jpeg": ".jpg",
        "image/png": ".png",
        "image/webp": ".webp",
        "application/pdf": ".pdf",
        "text/csv": ".csv",
        "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet": ".xlsx",
    }.get(mime_type, "")
