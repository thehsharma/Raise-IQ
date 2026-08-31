"""Live extraction provider, backed by the Anthropic API.

Design rules this file enforces:

1. **Structured output, never free text.** The model is asked to fill in a
   Pydantic schema. A reply that does not fit the schema is a failure, not
   something to parse out of prose with a regular expression.
2. **Null beats a guess.** The prompt says so repeatedly, and the schema allows
   it, because "not stated" is a legitimate and useful answer.
3. **Evidence with every value.** Each field carries the snippet of the
   customer's own words it came from, so a reviewer can check a number without
   re-reading the whole document.
4. **The model never sees money.** No rates, no costs, no margins are ever put
   in the prompt, and nothing commercial is ever asked of it.
5. **Failure is graceful.** Any API problem returns an ordinary result object
   with an error message, so the RFQ simply drops into manual review instead of
   the request 500-ing.
"""

from __future__ import annotations

import base64
import logging
import time

from app.core.config import get_settings
from app.core.errors import ConfigurationError
from app.services.ai.base import (
    ExtractionOutput,
    ExtractionResultBundle,
    compute_missing_fields,
    compute_overall_confidence,
)

logger = logging.getLogger("raiseiq.ai")

#: Kept out of the model's reach entirely: pricing, margins and capability
#: limits are decided by deterministic code, so they are never mentioned here.
SYSTEM_PROMPT = """
You read customer enquiries for a bright bar steel manufacturer and turn them
into structured technical specifications.

YOUR ONLY JOB IS TO READ. You do not price anything, you do not judge whether
the plant can make it, and you do not suggest alternatives.

Rules, in order of importance:

1. If the enquiry does not state something, return null for that field. Never
   infer, never guess, never fill a gap with what is typical. A missing value
   is reviewed by a person; a plausible wrong value is not, and it reaches a
   customer.

2. For every value you do return, put the customer's own words in
   source_snippet - the exact phrase you read it from. If you cannot point to
   the words, you have not read it, so return null.

3. Set confidence honestly. 1.0 means the enquiry states it explicitly.
   Lower means you interpreted something. Do not report high confidence to
   look useful.

4. Do not convert or normalise units. Report what is written. Conversion is
   done by tested code afterwards, exactly and identically every time.

5. Do not map a material grade to an equivalent grade unless the enquiry
   itself states the equivalence. Putting the wrong steel in a furnace is a
   serious and expensive error.

6. If the enquiry contains several distinct products, return one item per
   product.

7. Put anything genuinely unclear into ambiguities - a note a human can act
   on, such as a size that could be a diameter or a length.
""".strip()


class LiveExtractionProvider:
    """Extraction backed by a real language model."""

    name = "anthropic"

    def __init__(self) -> None:
        settings = get_settings()
        if not settings.ai_api_key:
            raise ConfigurationError(
                "AI extraction is set to live mode but no API key is configured. "
                "Set RAISEIQ_AI_API_KEY, or switch RAISEIQ_AI_MODE back to 'mock'."
            )
        try:
            import anthropic
        except ImportError as exc:  # pragma: no cover - depends on install
            raise ConfigurationError(
                "The 'anthropic' package is not installed. Run "
                "'pip install anthropic', or switch RAISEIQ_AI_MODE to 'mock'."
            ) from exc

        self._anthropic = anthropic
        self._client = anthropic.Anthropic(api_key=settings.ai_api_key, timeout=60.0)
        self._model = settings.ai_model

    def extract(self, text: str) -> ExtractionResultBundle:
        """Read a text enquiry."""
        return self._run(
            [{"role": "user", "content": f"Enquiry text:\n\n{text}"}],
            fallback_note="text extraction",
        )

    def extract_from_image(self, image_bytes: bytes, media_type: str) -> ExtractionResultBundle:
        """Read a photographed or screenshotted enquiry.

        This is what makes a WhatsApp screenshot or a scanned PDF usable: the
        model reads the picture directly, so no separate OCR step is needed.
        """
        encoded = base64.standard_b64encode(image_bytes).decode("utf-8")
        return self._run(
            [
                {
                    "role": "user",
                    "content": [
                        {
                            "type": "image",
                            "source": {
                                "type": "base64",
                                "media_type": media_type,
                                "data": encoded,
                            },
                        },
                        {
                            "type": "text",
                            "text": "Read this customer enquiry and extract the "
                            "specification. If part of it is illegible, return null "
                            "for those fields and say so in ambiguities.",
                        },
                    ],
                }
            ],
            fallback_note="image extraction",
        )

    # -- internals ----------------------------------------------------------

    def _run(self, messages: list[dict], fallback_note: str) -> ExtractionResultBundle:
        """Call the model and convert any failure into a usable result."""
        started = time.perf_counter()
        try:
            response = self._client.messages.parse(
                model=self._model,
                max_tokens=8000,
                system=SYSTEM_PROMPT,
                messages=messages,
                output_format=ExtractionOutput,
            )
            output = response.parsed_output
            if output is None:
                raise ValueError("The model returned no structured output.")

        except Exception as exc:  # noqa: BLE001 - every failure must be survivable
            return self._failure(exc, started, fallback_note)

        elapsed_ms = int((time.perf_counter() - started) * 1000)
        return ExtractionResultBundle(
            output=output,
            mode="live",
            model_used=self._model,
            processing_ms=elapsed_ms,
            missing_fields=compute_missing_fields(output),
            overall_confidence=compute_overall_confidence(output),
        )

    def _failure(self, exc: Exception, started: float, context: str) -> ExtractionResultBundle:
        """Turn an API failure into an empty result with a readable reason.

        The user is told what to do next; the technical detail goes to the log.
        An enquiry that cannot be read automatically is not lost - it simply
        needs typing in by hand, which is what happened before RaiseIQ existed.
        """
        anthropic = self._anthropic
        elapsed_ms = int((time.perf_counter() - started) * 1000)

        if isinstance(exc, anthropic.AuthenticationError):
            message = "The AI API key was rejected. Please check RAISEIQ_AI_API_KEY."
        elif isinstance(exc, anthropic.RateLimitError):
            message = "The AI service is rate limited right now. Please try again shortly."
        elif isinstance(exc, anthropic.APITimeoutError):
            message = "The AI service took too long to respond. Please try again."
        elif isinstance(exc, anthropic.APIConnectionError):
            message = "Could not reach the AI service. Check the network connection."
        elif isinstance(exc, anthropic.APIStatusError) and exc.status_code >= 500:
            message = "The AI service reported a problem on its side. Please try again shortly."
        elif isinstance(exc, anthropic.BadRequestError):
            message = "The AI service rejected this request. The document may be too large."
        else:
            message = "AI extraction could not be completed. Enter the details manually."

        logger.warning("Live %s failed: %s: %s", context, type(exc).__name__, exc)

        empty = ExtractionOutput()
        return ExtractionResultBundle(
            output=empty,
            mode="live",
            model_used=self._model,
            processing_ms=elapsed_ms,
            error_message=message,
            missing_fields=compute_missing_fields(empty),
            overall_confidence=0.0,
        )
