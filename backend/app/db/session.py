"""Database engine and session management.

One engine per process, one session per request. A session held open longer
than a request will eventually serve stale data or hold a lock; opening one per
query would throw away connection pooling. Per-request is the balance.
"""

from __future__ import annotations

from collections.abc import Generator

from sqlalchemy import create_engine
from sqlalchemy.orm import Session, sessionmaker

from app.core.config import get_settings

settings = get_settings()

#: SQLite needs one extra flag because FastAPI serves requests on a thread pool
#: and SQLite otherwise refuses to be used from a thread other than its
#: creator. PostgreSQL needs no such workaround.
_connect_args = (
    {"check_same_thread": False} if settings.database_url.startswith("sqlite") else {}
)

engine = create_engine(
    settings.database_url,
    connect_args=_connect_args,
    pool_pre_ping=True,
    echo=False,
)

SessionLocal = sessionmaker(bind=engine, autocommit=False, autoflush=False, class_=Session)


def get_db() -> Generator[Session, None, None]:
    """FastAPI dependency that yields a session and always closes it.

    The ``try/finally`` matters: without it, an exception mid-request would
    leak a connection, and after enough of those the pool runs dry and the
    whole service stops responding.
    """
    db = SessionLocal()
    try:
        yield db
    finally:
        db.close()
