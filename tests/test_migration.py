"""Tests for SQLite-to-company migration helpers."""

from sqlalchemy import create_engine
from sqlalchemy.orm import Session

from app.db.database import Base
from app.models import AdminAccount, Attendance, AuditLog, User
from scripts import migrate_sqlite_to_postgres as migration


def test_migrate_copies_entities_and_is_idempotent(tmp_path):
    source_db = tmp_path / "source.db"
    target_db = tmp_path / "target.db"
    source_url = f"sqlite:///{source_db}"
    target_url = f"sqlite:///{target_db}"

    source_engine = create_engine(source_url)
    Base.metadata.create_all(source_engine)
    with Session(source_engine) as source:
        admin = AdminAccount(
            id=1,
            email="owner@example.com",
            display_name="Owner",
            password_hash="hash",
            role="owner",
            is_active=True,
        )
        user = User(
            id=1,
            name="Employee",
            email="employee@example.com",
            employee_id="E001",
            embedding=b"0" * 2048,
            is_active=True,
        )
        attendance = Attendance(
            id=1,
            user_id=1,
            check_type="check_in",
            similarity=0.99,
        )
        audit = AuditLog(
            id=1,
            actor_admin_id=1,
            actor_email="owner@example.com",
            action="admin.login",
            target_type="admin_account",
            target_id="1",
            details={},
        )
        source.add_all([admin, user, attendance, audit])
        source.commit()
    source_engine.dispose()

    first = migration.migrate(source_url, target_url, copy_photo_files=False)
    second = migration.migrate(source_url, target_url, copy_photo_files=False)

    assert first["users"] == 1
    assert first["admins"] == 1
    assert first["attendance"] == 1
    assert first["audit_logs"] == 1
    assert second["attendance"] == 1
    assert second["audit_logs"] == 1
