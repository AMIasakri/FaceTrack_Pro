"""
FaceTrack Pro - Database Connection
SQLAlchemy setup (SQLite for Phase 1, PostgreSQL later).
"""

import logging
from collections.abc import Generator
from pathlib import Path

from sqlalchemy import create_engine, event
from sqlalchemy.engine import make_url
from sqlalchemy.orm import DeclarativeBase, Session, sessionmaker

from app.config import BASE_DIR, settings

logger = logging.getLogger(__name__)


def _resolve_url(url: str) -> str:
    """Make relative SQLite paths independent of the current working directory."""
    parsed = make_url(url)
    if parsed.get_backend_name() == "sqlite" and parsed.database not in (None, "", ":memory:"):
        db_path = Path(str(parsed.database))
        if not db_path.is_absolute():
            db_path = BASE_DIR / db_path
        db_path.parent.mkdir(parents=True, exist_ok=True)
        return parsed.set(database=str(db_path)).render_as_string(hide_password=False)
    return url


DATABASE_URL = _resolve_url(settings.DATABASE_URL)
IS_SQLITE = DATABASE_URL.startswith("sqlite")

# === Engine ===
engine_kwargs = {
    "connect_args": {"check_same_thread": False} if IS_SQLITE else {},
    "pool_pre_ping": True,
    "echo": False,
}
if not IS_SQLITE:
    engine_kwargs.update(
        pool_size=settings.DB_POOL_SIZE,
        max_overflow=settings.DB_MAX_OVERFLOW,
        pool_recycle=settings.DB_POOL_RECYCLE_SECONDS,
    )
engine = create_engine(DATABASE_URL, **engine_kwargs)


if IS_SQLITE:

    @event.listens_for(engine, "connect")
    def _sqlite_pragmas(dbapi_connection, _record) -> None:  # pragma: no cover - trivial
        cursor = dbapi_connection.cursor()
        cursor.execute("PRAGMA journal_mode=WAL")
        cursor.execute("PRAGMA foreign_keys=ON")
        cursor.execute("PRAGMA busy_timeout=5000")
        cursor.close()


# === Session ===
SessionLocal = sessionmaker(autocommit=False, autoflush=False, bind=engine)


# === Base Model ===
class Base(DeclarativeBase):
    """Base class for all ORM models."""


# === Dependency ===
def get_db() -> Generator[Session, None, None]:
    """FastAPI dependency that provides a database session."""
    db = SessionLocal()
    try:
        yield db
    finally:
        db.close()


def init_db() -> None:
    """Create all tables (idempotent). Called on application startup."""
    # Import models so they're registered with Base.metadata
    from app.models import admin_account, attendance, calendar, user  # noqa: F401

    if settings.AUTO_CREATE_SCHEMA:
        Base.metadata.create_all(bind=engine)
    from app.services.admin_accounts import ensure_bootstrap_owner

    with SessionLocal() as db:
        ensure_bootstrap_owner(db)
    logger.info("Database ready: %s", engine.url.render_as_string(hide_password=True))
