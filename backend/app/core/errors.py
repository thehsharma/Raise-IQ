"""Error types and HTTP error handling.

Two goals:

1. Business logic raises plain Python exceptions and never imports FastAPI.
   That keeps the engines testable on their own.
2. The API layer turns those exceptions into a single, predictable JSON shape,
   and never leaks a stack trace to the user.
"""

from __future__ import annotations

import logging
import uuid
from typing import Any

from fastapi import FastAPI, Request
from fastapi.exceptions import RequestValidationError
from fastapi.responses import JSONResponse

logger = logging.getLogger("raiseiq")

# Status codes as plain integers. Starlette has renamed some of its status
# constants between versions; hard-coding the numbers keeps this module
# working across all of them.
HTTP_400_BAD_REQUEST = 400
HTTP_404_NOT_FOUND = 404
HTTP_422_UNPROCESSABLE_CONTENT = 422
HTTP_500_INTERNAL_SERVER_ERROR = 500
HTTP_503_SERVICE_UNAVAILABLE = 503


class RaiseIQError(Exception):
    """Base class for every error RaiseIQ raises on purpose."""

    code = "raiseiq_error"
    http_status = HTTP_400_BAD_REQUEST

    def __init__(self, message: str, details: list[str] | None = None) -> None:
        super().__init__(message)
        self.message = message
        self.details = details or []


class InvalidInputError(RaiseIQError):
    """The caller supplied values that are impossible or self-contradictory.

    Example: a process yield above 100%, or a negative quantity.
    """

    code = "invalid_input"
    http_status = HTTP_422_UNPROCESSABLE_CONTENT


class NotFoundError(RaiseIQError):
    """A requested record does not exist."""

    code = "not_found"
    http_status = HTTP_404_NOT_FOUND


class ConfigurationError(RaiseIQError):
    """The system is missing configuration it needs to answer the request.

    Example: live AI mode selected but no API key supplied.
    """

    code = "configuration_error"
    http_status = HTTP_503_SERVICE_UNAVAILABLE


def error_body(code: str, message: str, details: list[str] | None = None) -> dict[str, Any]:
    """Build the one error shape the whole API returns."""
    return {"error": {"code": code, "message": message, "details": details or []}}


def register_exception_handlers(app: FastAPI) -> None:
    """Attach handlers so every failure leaves as clean JSON."""

    @app.exception_handler(RaiseIQError)
    async def handle_known_error(_: Request, exc: RaiseIQError) -> JSONResponse:
        # Expected, explainable failures. Safe to show the user verbatim.
        return JSONResponse(
            status_code=exc.http_status,
            content=error_body(exc.code, exc.message, exc.details),
        )

    @app.exception_handler(RequestValidationError)
    async def handle_request_validation(_: Request, exc: RequestValidationError) -> JSONResponse:
        # Pydantic rejected the request body. Translate its output into short,
        # readable lines like "quantity_pieces: must be greater than 0".
        details = []
        for err in exc.errors():
            location = ".".join(str(part) for part in err.get("loc", ()) if part != "body")
            details.append(f"{location or 'request'}: {err.get('msg', 'invalid value')}")
        return JSONResponse(
            status_code=HTTP_422_UNPROCESSABLE_CONTENT,
            content=error_body(
                "validation_error",
                "Some of the values you sent are not valid. Please check the highlighted fields.",
                details,
            ),
        )

    @app.exception_handler(Exception)
    async def handle_unexpected(_: Request, exc: Exception) -> JSONResponse:
        # Anything we did not anticipate. Log the real cause with an id, but
        # show the user only a generic message plus that id, so a stack trace
        # never reaches a browser.
        incident_id = uuid.uuid4().hex[:12]
        logger.exception("Unhandled error [incident=%s]: %s", incident_id, exc)
        return JSONResponse(
            status_code=HTTP_500_INTERNAL_SERVER_ERROR,
            content=error_body(
                "internal_error",
                "Something went wrong on our side. Please try again, and quote "
                f"reference {incident_id} if it keeps happening.",
                [],
            ),
        )
