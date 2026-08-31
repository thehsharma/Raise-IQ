"""FastAPI application entry point.

Run locally with:

    uvicorn app.main:app --reload

Then open http://127.0.0.1:8000/docs for interactive API documentation.
"""

from __future__ import annotations

import logging

from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware

from app import __version__
from app.api.v1.router import api_router
from app.core.config import Settings, get_settings
from app.core.errors import register_exception_handlers

DESCRIPTION = """
RaiseIQ - AI-assisted RFQ-to-quotation copilot for bright bar manufacturing.

**Design rule:** AI is used only to read and understand unstructured customer
enquiries. Every commercial number - weight, cost, margin, tax, quotation
value - is produced by deterministic, unit-tested code in this API. No language
model is ever asked to invent a price.
""".strip()


def create_app(settings: Settings | None = None) -> FastAPI:
    """Build the FastAPI application.

    Written as a factory rather than a bare module-level ``app`` so tests can
    construct an isolated instance with their own settings.
    """
    settings = settings or get_settings()

    logging.basicConfig(
        level=logging.DEBUG if settings.debug else logging.INFO,
        format="%(asctime)s %(levelname)-8s %(name)s: %(message)s",
    )

    app = FastAPI(
        title=settings.app_name,
        description=DESCRIPTION,
        version=__version__,
        docs_url=settings.docs_url,
        redoc_url=None if settings.is_production else "/redoc",
        openapi_url=None if settings.is_production else "/openapi.json",
    )

    # Only the origins listed in configuration may call this API from a browser.
    # A wildcard here would let any website on the internet make authenticated
    # requests on a logged-in user's behalf.
    app.add_middleware(
        CORSMiddleware,
        allow_origins=settings.cors_origins,
        allow_credentials=True,
        allow_methods=["GET", "POST", "PATCH", "PUT", "DELETE"],
        allow_headers=["Authorization", "Content-Type"],
    )

    register_exception_handlers(app)
    app.include_router(api_router, prefix=settings.api_v1_prefix)

    @app.get("/", tags=["system"], summary="Service banner")
    def root() -> dict[str, str]:
        return {
            "service": settings.app_name,
            "version": __version__,
            "docs": settings.docs_url or "disabled in production",
            "api": settings.api_v1_prefix,
        }

    return app


app = create_app()
