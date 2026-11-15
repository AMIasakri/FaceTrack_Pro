"""
FaceTrack Pro - Database Connection
SQLAlchemy setup for SQLite (Phase 1).
"""

from collections.abc import Generator

from sqlalchemy import create_engine
from sqlalchemy.orm import DeclarativeBase, Session, sessionmaker

from app.config import settings

# === Engine ===
# SQLite needs check_same_thread=False for FastAPI
connect_args = {"check_same_thread": False} if settings.DATABASE_URL.startswith("sqlite") else {}

engine = create_engine(
    settings.DATABASE_URL,
    connect_args=connect_args,
    echo=False,  # لاگ‌های SQL رو خاموش می‌کنه
)

# === Session ===
SessionLocal = sessionmaker(autocommit=False, autoflush=False, bind=engine)


# === Base Model ===
class Base(DeclarativeBase):
    """Base class for all ORM models."""

    pass


# === Dependency ===
def get_db() -> Generator[Session, None, None]:
    """
    FastAPI dependency that provides a database session.

    Usage:
        @app.get("/")
        def endpoint(db: Session = Depends(get_db)):
            ...
    """
    db = SessionLocal()
    try:
        yield db
    finally:
        db.close()


def init_db() -> None:
    """
    Initialize database (create all tables).

    Call this on application startup.
    """
    # Import models so they're registered with Base.metadata
    from app.models import user  # noqa: F401

    Base.metadata.create_all(bind=engine)
    print(f"✅ Database initialized: {settings.DATABASE_URL}")