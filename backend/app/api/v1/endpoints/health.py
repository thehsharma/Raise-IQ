"""Health and readiness endpoints."""

from __future__ import annotations

from fastapi import APIRouter
from pydantic import BaseModel

from app import __version__
from app.core.config import Settings, get_settings

router = APIRouter(tags=["system"])


class HealthResponse(BaseModel):
    status: str
    app_name: str
    version: str
    environment: str
    ai_mode: str


@router.get("/health", response_model=HealthResponse, summary="Service health check")
def health() -> HealthResponse:
    """Confirm the API is up and report how it is configured.

    Deliberately reports ``ai_mode`` so anyone looking at a demo can see at a
    glance whether extraction is running against a real model or the offline
    mock. It never reports the API key itself.
    """
    settings: Settings = get_settings()
    return HealthResponse(
        status="ok",
        app_name=settings.app_name,
        version=__version__,
        environment=settings.environment.value,
        ai_mode=settings.ai_mode.value,
    )
