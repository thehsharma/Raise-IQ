"""AI extraction providers.

The rest of the application calls :func:`get_extraction_provider` and never
imports a provider directly. Swapping vendor, or running offline, is then a
configuration change rather than a code change.
"""

from __future__ import annotations

from app.core.config import AIMode, get_settings
from app.services.ai.base import (
    CRITICAL_FIELDS,
    EXTRACTABLE_FIELDS,
    ExtractedItem,
    ExtractionOutput,
    ExtractionProvider,
    ExtractionResultBundle,
    FieldValue,
    compute_missing_fields,
    compute_overall_confidence,
)
from app.services.ai.mock import MockExtractionProvider

__all__ = [
    "CRITICAL_FIELDS", "EXTRACTABLE_FIELDS",
    "ExtractedItem", "ExtractionOutput", "ExtractionProvider",
    "ExtractionResultBundle", "FieldValue",
    "compute_missing_fields", "compute_overall_confidence",
    "get_extraction_provider", "MockExtractionProvider",
]


def get_extraction_provider() -> ExtractionProvider:
    """Return the extractor the current configuration asks for.

    The live provider is imported lazily so that mock mode never needs the
    ``anthropic`` package installed at all.
    """
    settings = get_settings()
    if settings.ai_mode is AIMode.LIVE:
        from app.services.ai.live import LiveExtractionProvider

        return LiveExtractionProvider()
    return MockExtractionProvider()
