"""Migrate FaceTrack data from SQLite to PostgreSQL."""

import argparse
import os
import shutil
import subprocess
import sys
from pathlib import Path

from sqlalchemy import create_engine, func, select
from sqlalchemy.engine import make_url
from sqlalchemy.orm import Session

from app.db.database import Base
from app.models import AdminAccount, Attendance, AuditLog, User

ROOT = Path(__file__).resolve().parent.parent


def migration_counts(db: Session) -> dict[str, int]:
    return {
        "users": db.scalar(select(func.count(User.id))) or 0,
        "attendance": db.scalar(select(func.count(Attendance.id))) or 0,
        "admins": db.scalar(select(func.count(AdminAccount.id))) or 0,
        "audit_logs": db.scalar(select(func.count(AuditLog.id))) or 0,
    }


def copy_users(source: Session, target: Session) -> dict[int, int]:
    id_map: dict[int, int] = {}
    for source_user in source.scalars(select(User).order_by(User.id)).all():
        existing = None
        if source_user.email:
            existing = target.scalar(select(User).where(User.email == source_user.email))
        if existing is None and source_user.employee_id:
            existing = target.scalar(
                select(User).where(User.employee_id == source_user.employee_id)
            )
        if existing is not None:
            id_map[source_user.id] = existing.id
            continue
        target_user = target.get(User, source_user.id)
        if target_user is None:
            target_user = User(
                id=source_user.id,
                name=source_user.name,
                email=source_user.email,
                employee_id=source_user.employee_id,
                embedding=source_user.embedding,
                is_active=source_user.is_active,
                created_at=source_user.created_at,
                updated_at=source_user.updated_at,
            )
            target.add(target_user)
            target.flush()
        id_map[source_user.id] = target_user.id
    target.commit()
    return id_map


def copy_admins(source: Session, target: Session) -> dict[int, int]:
    id_map: dict[int, int] = {}
    for source_admin in source.scalars(select(AdminAccount).order_by(AdminAccount.id)).all():
        existing = target.scalar(
            select(AdminAccount).where(AdminAccount.email == source_admin.email)
        )
        if existing is not None:
            id_map[source_admin.id] = existing.id
            continue
        target_admin = target.get(AdminAccount, source_admin.id)
        if target_admin is None:
            target_admin = AdminAccount(
                id=source_admin.id,
                email=source_admin.email,
                display_name=source_admin.display_name,
                password_hash=source_admin.password_hash,
                role=source_admin.role,
                is_active=source_admin.is_active,
                token_version=source_admin.token_version,
                must_change_password=source_admin.must_change_password,
                created_at=source_admin.created_at,
                updated_at=source_admin.updated_at,
                last_login_at=source_admin.last_login_at,
            )
            target.add(target_admin)
            target.flush()
        id_map[source_admin.id] = target_admin.id
    target.commit()
    return id_map


def copy_attendance(
    source: Session,
    target: Session,
    user_id_map: dict[int, int],
) -> int:
    copied = 0
    for source_record in source.scalars(select(Attendance).order_by(Attendance.id)).all():
        target_user_id = user_id_map.get(source_record.user_id)
        if target_user_id is None or target.get(Attendance, source_record.id) is not None:
            continue
        target.add(
            Attendance(
                id=source_record.id,
                user_id=target_user_id,
                timestamp=source_record.timestamp,
                check_type=source_record.check_type,
                similarity=source_record.similarity,
                notes=source_record.notes,
            )
        )
        copied += 1
    target.commit()
    return copied


def copy_audit_logs(
    source: Session,
    target: Session,
    admin_id_map: dict[int, int],
) -> int:
    copied = 0
    for source_event in source.scalars(select(AuditLog).order_by(AuditLog.id)).all():
        if target.get(AuditLog, source_event.id) is not None:
            continue
        actor_id = (
            admin_id_map.get(source_event.actor_admin_id)
            if source_event.actor_admin_id is not None
            else None
        )
        target.add(
            AuditLog(
                id=source_event.id,
                actor_admin_id=actor_id,
                actor_email=source_event.actor_email,
                action=source_event.action,
                target_type=source_event.target_type,
                target_id=source_event.target_id,
                details=source_event.details,
                created_at=source_event.created_at,
            )
        )
        copied += 1
    target.commit()
    return copied


def copy_photos(
    source_photos: Path,
    target_photos: Path,
    user_id_map: dict[int, int],
) -> int:
    copied = 0
    target_photos.mkdir(parents=True, exist_ok=True)
    for source_id, target_id in user_id_map.items():
        source = source_photos / f"{source_id}.jpg"
        destination = target_photos / f"{target_id}.jpg"
        if source.is_file() and source != destination:
            shutil.copy2(source, destination)
            copied += 1
    return copied


def migrate(
    source_url: str,
    target_url: str,
    copy_photo_files: bool,
) -> dict[str, int]:
    source_engine = create_engine(source_url)
    target_engine = create_engine(target_url)
    Base.metadata.create_all(target_engine)
    with Session(source_engine) as source, Session(target_engine) as target:
        user_map = copy_users(source, target)
        admin_map = copy_admins(source, target)
        attendance_count = copy_attendance(source, target, user_map)
        audit_count = copy_audit_logs(source, target, admin_map)
        counts = migration_counts(target)
    source_engine.dispose()
    target_engine.dispose()

    photo_count = 0
    if copy_photo_files:
        photo_count = copy_photos(
            ROOT / "data" / "faces",
            ROOT / "data" / "faces",
            user_map,
        )
    counts["attendance_copied"] = attendance_count
    counts["audit_logs_copied"] = audit_count
    counts["photos_copied"] = photo_count
    return counts


def main() -> int:
    parser = argparse.ArgumentParser(description="Migrate FaceTrack SQLite data to PostgreSQL.")
    parser.add_argument(
        "--source",
        default="sqlite:///./data/facetrack.db",
        help="SQLAlchemy SQLite source URL",
    )
    parser.add_argument("--target", required=True, help="SQLAlchemy PostgreSQL target URL")
    parser.add_argument("--copy-photos", action="store_true")
    parser.add_argument("--confirm", help="Use --confirm MIGRATE")
    parser.add_argument("--dry-run", action="store_true")
    args = parser.parse_args()

    source_url = make_url(args.source)
    target_url = make_url(args.target)
    if source_url.get_backend_name() != "sqlite":
        parser.error("--source must be a SQLite URL")
    if target_url.get_backend_name() == "sqlite":
        parser.error("--target must be a PostgreSQL URL")
    if not args.dry_run and args.confirm != "MIGRATE":
        parser.error("--confirm MIGRATE is required")

    source_engine = create_engine(args.source)
    with Session(source_engine) as source:
        counts = migration_counts(source)
    source_engine.dispose()
    print("Source data:", counts)
    if args.dry_run:
        print("Dry run only; no data was written.")
        return 0

    environment = os.environ.copy()
    environment["DATABASE_URL"] = args.target
    subprocess.run(
        [sys.executable, "-m", "alembic", "upgrade", "head"],
        cwd=ROOT,
        env=environment,
        check=True,
    )
    result = migrate(args.source, args.target, args.copy_photos)
    print("Migration completed:", result)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
