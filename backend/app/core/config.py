"""Application settings.

Every value here can be overridden by an environment variable prefixed with
``RAISEIQ_`` (see ``.env.example``). Keeping configuration in one typed place
means no module ever reads ``os.environ`` directly, and no secret is ever
hard-coded in source.
"""

from __future__ import annotations

from enum import Enum
from functools import lru_cache

from pydantic import Field, field_validator
from pydantic_settings import BaseSettings, SettingsConfigDict


class Environment(str, Enum):
    """Which deployment the process is running in."""

    DEVELOPMENT = "development"
    STAGING = "staging"
    PRODUCTION = "production"


class AIMode(str, Enum):
    """Where AI extraction results come from.

    ``MOCK`` keeps the whole product usable with no API key and no network,
    which is what makes the test suite and offline demos possible.
    """

    MOCK = "mock"
    LIVE = "live"


class Settings(BaseSettings):
    """Typed application configuration, loaded once at startup."""

    model_config = SettingsConfigDict(
        env_prefix="RAISEIQ_",
        env_file=".env",
        env_file_encoding="utf-8",
        extra="ignore",
    )

    # Application
    app_name: str = "RaiseIQ"
    environment: Environment = Environment.DEVELOPMENT
    debug: bool = True
    api_v1_prefix: str = "/api/v1"

    # Server
    host: str = "127.0.0.1"
    port: int = 8000

    # Security
    cors_origins: list[str] = Field(default_factory=lambda: ["http://localhost:3000"])
    max_upload_bytes: int = 10 * 1024 * 1024  # 10 MB

    # Database
    database_url: str = "sqlite:///./raiseiq.db"

    # AI provider. The key is optional precisely because mock mode must work
    # without one.
    ai_mode: AIMode = AIMode.MOCK
    ai_model: str = "claude-sonnet-5"
    ai_api_key: str | None = None

    @field_validator("cors_origins", mode="before")
    @classmethod
    def _split_cors_origins(cls, value: object) -> object:
        """Allow CORS origins to be given as a comma-separated string.

        Environment variables are always strings, so ``"a,b"`` has to become
        ``["a", "b"]`` before pydantic validates it as a list.
        """
        if isinstance(value, str):
            return [origin.strip() for origin in value.split(",") if origin.strip()]
        return value

    @property
    def is_production(self) -> bool:
        return self.environment is Environment.PRODUCTION

    @property
    def docs_url(self) -> str | None:
        """Hide interactive API docs in production."""
        return None if self.is_production else "/docs"


@lru_cache
def get_settings() -> Settings:
    """Return the process-wide settings singleton.

    ``lru_cache`` means the ``.env`` file is parsed once, not on every request.
    """
    return Settings()
