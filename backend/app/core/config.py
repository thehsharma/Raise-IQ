"""Application settings.

Every value here can be overridden by an environment variable prefixed with
``RAISEIQ_`` (see ``.env.example``). Keeping configuration in one typed place
means no module ever reads ``os.environ`` directly, and no secret is ever
hard-coded in source.
"""

from __future__ import annotations

from enum import Enum
from functools import lru_cache

from pydantic import Field, field_validator, model_validator
from pydantic_settings import BaseSettings, SettingsConfigDict


class Environment(str, Enum):
    """Which deployment the process is running in."""

    DEVELOPMENT = "development"
    STAGING = "staging"
    PRODUCTION = "production"


class WhatsAppMode(str, Enum):
    """Where WhatsApp messages go.

    ``MOCK`` records outbound messages in the database and sends nothing, so
    the whole conversation flow can be built, demonstrated and tested with no
    Meta account and no network.
    """

    MOCK = "mock"
    LIVE = "live"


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
    #: Both spellings of the dev server are allowed by default.
    #: "localhost:3000" and "127.0.0.1:3000" are DIFFERENT origins to a browser,
    #: and people type whichever they happen to have in their history - listing
    #: only one produces a CORS failure that looks like the backend is down.
    cors_origins: list[str] = Field(
        default_factory=lambda: ["http://localhost:3000", "http://127.0.0.1:3000"]
    )
    max_upload_bytes: int = 10 * 1024 * 1024  # 10 MB

    #: Signs login tokens. The default below is a development convenience only;
    #: a validator below refuses to let it reach production.
    secret_key: str = "dev-only-insecure-secret-key-change-me-in-production"
    jwt_algorithm: str = "HS256"
    #: bcrypt work factor. 12 is the production default; tests lower it,
    #: because hashing at production strength makes a suite crawl for no
    #: extra safety.
    bcrypt_rounds: int = 12
    access_token_expire_minutes: int = 8 * 60  # one working day

    #: Where uploaded enquiry documents are written. Outside the repository:
    #: customer files must never end up in git.
    upload_dir: str = "./storage/uploads"
    allowed_upload_extensions: list[str] = Field(
        default_factory=lambda: [".pdf", ".png", ".jpg", ".jpeg", ".webp", ".csv", ".xlsx", ".txt"]
    )

    # ---------------------------------------------------------------
    # Commercial policy. ALL PLACEHOLDER VALUES.
    #
    # These thresholds decide when a quotation needs management approval. The
    # real numbers are a Raise Industries business decision - see
    # docs/FACTORY_DATA_REQUIRED.md section 3. They live in configuration, not
    # in code, so they can be corrected without a release.
    # ---------------------------------------------------------------
    approval_min_margin_percent: float = 12.0
    approval_max_discount_percent: float = 5.0
    approval_order_value_threshold: float = 500_000.0
    quotation_validity_days: int = 15
    #: Set false once the thresholds above are confirmed by management.
    commercial_policy_is_demo: bool = True

    # Company details printed on quotations. Placeholders until supplied.
    company_name: str = "Raise Industries"
    company_address: str = "Faridabad, Haryana, India"
    company_gst: str = ""
    company_email: str = ""
    company_phone: str = ""

    # ---------------------------------------------------------------
    # WhatsApp Business Cloud API (Module U)
    #
    # The OFFICIAL Meta API is the only supported route. Libraries that drive
    # WhatsApp Web with a browser (whatsapp-web.js, Baileys and similar) are
    # deliberately not used: they automate a personal account, breach the
    # WhatsApp Business Terms, and get the company's number banned - which for
    # a manufacturer is the number customers already have.
    #
    # Everything below is optional. With whatsapp_mode left at "mock" the
    # feature is fully usable offline, with no Meta account at all.
    # ---------------------------------------------------------------
    whatsapp_enabled: bool = False
    whatsapp_mode: WhatsAppMode = WhatsAppMode.MOCK
    #: Echoed back during Meta's webhook verification handshake.
    whatsapp_verify_token: str | None = None
    #: Used to check the X-Hub-Signature-256 header on every inbound webhook.
    #: Without it, anyone who learns the URL can post fake customer enquiries.
    whatsapp_app_secret: str | None = None
    whatsapp_access_token: str | None = None
    whatsapp_phone_number_id: str | None = None
    whatsapp_api_version: str = "v21.0"
    #: WhatsApp only allows free-form replies within 24 hours of the customer's
    #: last message. Outside it, an approved template is required.
    whatsapp_session_window_hours: int = 24

    # Database
    database_url: str = "sqlite:///./raiseiq.db"

    # AI provider. The key is optional precisely because mock mode must work
    # without one.
    ai_mode: AIMode = AIMode.MOCK
    ai_model: str = "claude-opus-5"
    ai_api_key: str | None = None

    @field_validator("allowed_upload_extensions", "cors_origins", mode="before")
    @classmethod
    def _split_list(cls, value: object) -> object:
        """Accept a comma-separated string for any list setting."""
        if isinstance(value, str):
            return [part.strip() for part in value.split(",") if part.strip()]
        return value

    @model_validator(mode="after")
    def _refuse_insecure_production_config(self) -> "Settings":
        """Stop the process rather than run production with a known-weak key.

        A default secret key that ships in a public repository is the same as no
        authentication at all - anyone can forge a login token. Failing loudly at
        startup is far better than running insecurely and never noticing.
        """
        if self.environment is Environment.PRODUCTION:
            if self.secret_key.startswith("dev-only"):
                raise ValueError(
                    "RAISEIQ_SECRET_KEY is still the development default. "
                    "Set a strong random value before running in production."
                )
            if len(self.secret_key) < 32:
                raise ValueError(
                    "RAISEIQ_SECRET_KEY must be at least 32 characters in production."
                )
            if "*" in self.cors_origins:
                raise ValueError("CORS origins must not include '*' in production.")

        # An unverified webhook lets anyone who finds the URL inject fake
        # customer enquiries into the business. Refuse to run that way.
        if self.whatsapp_enabled and self.whatsapp_mode is WhatsAppMode.LIVE:
            missing = [
                name
                for name, value in (
                    ("RAISEIQ_WHATSAPP_APP_SECRET", self.whatsapp_app_secret),
                    ("RAISEIQ_WHATSAPP_ACCESS_TOKEN", self.whatsapp_access_token),
                    ("RAISEIQ_WHATSAPP_PHONE_NUMBER_ID", self.whatsapp_phone_number_id),
                    ("RAISEIQ_WHATSAPP_VERIFY_TOKEN", self.whatsapp_verify_token),
                )
                if not value
            ]
            if missing:
                raise ValueError(
                    "Live WhatsApp mode needs: " + ", ".join(missing)
                )
        return self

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
