"""Shared test fixtures.

Each test run gets its own throwaway SQLite database file, created from the
models and deleted afterwards. Using a real file rather than ``:memory:``
because FastAPI serves requests on a thread pool, and an in-memory SQLite
database is not shared between threads.
"""

from __future__ import annotations

import os
import tempfile
import time

# These must be set BEFORE any app module is imported, because settings are
# cached the first time they are read.
#
# A low bcrypt work factor keeps the suite fast; production keeps the default 12.
os.environ.setdefault("RAISEIQ_BCRYPT_ROUNDS", "4")
# The WhatsApp channel is off by default; tests that need it switch it on.
os.environ.setdefault("RAISEIQ_WHATSAPP_ENABLED", "true")
# Uploads go to a throwaway directory, never into the project tree.
os.environ.setdefault(
    "RAISEIQ_UPLOAD_DIR", os.path.join(tempfile.gettempdir(), "raiseiq_test_uploads")
)

from collections.abc import Generator

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import create_engine
from sqlalchemy.orm import Session, sessionmaker

from app.core.security import hash_password
from app.db.session import get_db
from app.main import create_app
from app.models import Base, User, UserRole


@pytest.fixture(scope="session")
def _engine():
    """A temporary database that exists only for this test run."""
    handle, path = tempfile.mkstemp(suffix=".db", prefix="raiseiq_test_")
    os.close(handle)
    engine = create_engine(f"sqlite:///{path}", connect_args={"check_same_thread": False})
    Base.metadata.create_all(engine)
    yield engine
    engine.dispose()
    os.unlink(path)


@pytest.fixture
def db(_engine) -> Generator[Session, None, None]:
    """A session bound to the test database.

    Every table is emptied afterwards so tests cannot leak state into each
    other - a test that passes alone but fails in a suite is usually this.
    """
    factory = sessionmaker(bind=_engine, autocommit=False, autoflush=False)
    session = factory()
    try:
        yield session
    finally:
        session.close()
        with _engine.begin() as conn:
            for table in reversed(Base.metadata.sorted_tables):
                conn.exec_driver_sql(f"DELETE FROM {table.name}")


@pytest.fixture
def client(db: Session) -> Generator[TestClient, None, None]:
    """A test client whose requests use the same session as the test itself."""
    app = create_app()
    app.dependency_overrides[get_db] = lambda: db
    with TestClient(app) as test_client:
        yield test_client
    app.dependency_overrides.clear()


# --------------------------------------------------------------------------
# User fixtures. Password is the same for all of them to keep tests readable.
# --------------------------------------------------------------------------

TEST_PASSWORD = "test-password-123"


def _make_user(db: Session, email: str, role: UserRole, name: str) -> User:
    user = User(
        email=email,
        full_name=name,
        hashed_password=hash_password(TEST_PASSWORD),
        role=role,
    )
    db.add(user)
    db.commit()
    db.refresh(user)
    return user


@pytest.fixture
def admin_user(db: Session) -> User:
    return _make_user(db, "admin@example.com", UserRole.ADMIN, "Demo Admin")


@pytest.fixture
def sales_user(db: Session) -> User:
    return _make_user(db, "sales@example.com", UserRole.SALES, "Demo Sales")


@pytest.fixture
def costing_user(db: Session) -> User:
    return _make_user(db, "costing@example.com", UserRole.COSTING, "Demo Costing")


@pytest.fixture
def management_user(db: Session) -> User:
    return _make_user(db, "management@example.com", UserRole.MANAGEMENT, "Demo Management")


@pytest.fixture
def viewer_user(db: Session) -> User:
    return _make_user(db, "viewer@example.com", UserRole.VIEWER, "Demo Viewer")


@pytest.fixture
def auth_headers(client: TestClient):
    """Factory that logs a user in and returns the header to send.

    Returned as a function rather than a value so one test can act as two
    different people - which is exactly what a permissions test needs.
    """

    def _headers(user: User) -> dict[str, str]:
        response = client.post(
            "/api/v1/auth/login", json={"email": user.email, "password": TEST_PASSWORD}
        )
        assert response.status_code == 200, response.text
        return {"Authorization": f"Bearer {response.json()['access_token']}"}

    return _headers


# --------------------------------------------------------------------------
# Master data fixtures (demo capability rules and stock)
# --------------------------------------------------------------------------


@pytest.fixture
def capabilities(db: Session):
    """Load the demo plant capability rules the feasibility engine reads."""
    from app.db.seed import DEMO_CAPABILITIES
    from app.models import ProcessCapability

    rows = [ProcessCapability(**payload, is_demo_data=True) for payload in DEMO_CAPABILITIES]
    db.add_all(rows)
    db.commit()
    return rows


@pytest.fixture
def stock(db: Session):
    """Load demo inventory."""
    from app.db.seed import DEMO_INVENTORY
    from app.models import InventoryItem

    rows = [InventoryItem(**payload, is_demo_data=True) for payload in DEMO_INVENTORY]
    db.add_all(rows)
    db.commit()
    return rows


@pytest.fixture
def material_rates(db: Session):
    """Load the material master and demo purchase rates."""
    from app.db.seed import _seed_materials, _seed_rates

    _seed_materials(db)
    _seed_rates(db)
    db.commit()


@pytest.fixture
def master_data(db: Session, capabilities, stock, material_rates):
    """Everything the commercial flow needs: capabilities, stock and rates."""
    return True


@pytest.fixture
def whatsapp(db: Session):
    """A fresh mock WhatsApp provider for each test.

    The provider is cached process-wide so it keeps its record of what it sent,
    so the cache has to be cleared between tests or one test sees another's
    messages.
    """
    from app.services.whatsapp import get_whatsapp_provider, reset_provider_cache

    reset_provider_cache()
    provider = get_whatsapp_provider()
    yield provider
    reset_provider_cache()


def whatsapp_payload(
    text: str | None = "EN8 round bar 28mm dia x 3 mtr, h9, 5 MT",
    *,
    timestamp: int | None = None,
    wa_id: str = "919000000001",
    name: str = "Demo Buyer",
    message_id: str = "wamid.TEST001",
    message_type: str = "text",
    media_id: str | None = None,
    mime_type: str | None = None,
    caption: str | None = None,
) -> dict:
    """Build a webhook body in the exact shape Meta sends."""
    # A current timestamp, not a fixed one. WhatsApp only permits a free-form
    # reply within 24 hours of the customer's last message, so a hardcoded
    # epoch would put every test message outside the window and no reply would
    # ever be sent.
    message: dict = {
        "from": wa_id,
        "id": message_id,
        "timestamp": str(timestamp if timestamp is not None else int(time.time())),
        "type": message_type,
    }
    if message_type == "text":
        message["text"] = {"body": text}
    else:
        message[message_type] = {
            "id": media_id or "media.123",
            "mime_type": mime_type or "image/jpeg",
        }
        if caption:
            message[message_type]["caption"] = caption

    return {
        "object": "whatsapp_business_account",
        "entry": [
            {
                "id": "WABA_ID",
                "changes": [
                    {
                        "field": "messages",
                        "value": {
                            "messaging_product": "whatsapp",
                            "metadata": {
                                "display_phone_number": "15550001",
                                "phone_number_id": "PHONE_ID",
                            },
                            "contacts": [
                                {"profile": {"name": name}, "wa_id": wa_id}
                            ],
                            "messages": [message],
                        },
                    }
                ],
            }
        ],
    }
