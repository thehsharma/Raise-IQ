"""WhatsApp channel (Module U).

Nothing outside this package chooses a provider. Swapping transport, or running
entirely offline, is a configuration change.
"""

from __future__ import annotations

from functools import lru_cache

from app.core.config import WhatsAppMode, get_settings
from app.services.whatsapp.base import (
    InboundMessage,
    MediaDownload,
    SendResult,
    WhatsAppProvider,
    parse_statuses,
    parse_webhook,
    verify_signature,
    verify_subscription,
)
from app.services.whatsapp.mock import MockWhatsAppProvider

__all__ = [
    "InboundMessage", "MediaDownload", "SendResult", "WhatsAppProvider",
    "parse_statuses", "parse_webhook", "verify_signature", "verify_subscription",
    "get_whatsapp_provider", "reset_provider_cache", "MockWhatsAppProvider",
]


@lru_cache(maxsize=1)
def get_whatsapp_provider() -> WhatsAppProvider:
    """Return the transport the current configuration asks for.

    Cached so the mock provider keeps its record of what it sent across a
    request, and so the live client reuses one connection pool.
    """
    settings = get_settings()
    if settings.whatsapp_mode is WhatsAppMode.LIVE:
        from app.services.whatsapp.cloud_api import CloudAPIProvider

        return CloudAPIProvider()
    return MockWhatsAppProvider()


def reset_provider_cache() -> None:
    """Drop the cached provider. Used by tests that change configuration."""
    get_whatsapp_provider.cache_clear()
