"""
FaceTrack Pro - Attendance recording (server-side, never trusted from the client).
"""

import threading
from collections.abc import Iterator
from contextlib import contextmanager
from datetime import timedelta

from redis.exceptions import LockError, RedisError
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.config import settings
from app.core.redis_state import redis_client
from app.core.time_utils import to_iso, utcnow
from app.models.attendance import Attendance
from app.models.user import User

CHECK_TYPES = ("check_in", "check_out")
_attendance_lock = threading.Lock()


@contextmanager
def attendance_lock(user_id: int, check_type: str) -> Iterator[None]:
    client = redis_client()
    if client is None:
        with _attendance_lock:
            yield
        return
    try:
        with client.lock(
            f"facetrack:attendance:{user_id}:{check_type}",
            timeout=10,
            blocking_timeout=5,
        ):
            yield
    except (LockError, RedisError) as error:
        raise RuntimeError("Attendance coordination service is unavailable") from error


def record_attendance(
    db: Session,
    user: User,
    similarity: float,
    check_type: str = "check_in",
    notes: str | None = None,
) -> tuple[Attendance, bool]:
    """
    Record a check-in/out unless the same type was already recorded within the cooldown.

    Returns:
        (attendance record, created) - ``created`` is False for a duplicate.
    """
    if check_type not in CHECK_TYPES:
        raise ValueError(f"check_type must be one of {CHECK_TYPES}")

    with attendance_lock(user.id, check_type):
        since = utcnow() - timedelta(minutes=settings.ATTENDANCE_COOLDOWN_MINUTES)
        recent = db.scalars(
            select(Attendance)
            .where(
                Attendance.user_id == user.id,
                Attendance.check_type == check_type,
                Attendance.timestamp >= since,
            )
            .order_by(Attendance.timestamp.desc())
            .limit(1)
        ).first()
        if recent is not None:
            return recent, False

        record = Attendance(
            user_id=user.id, check_type=check_type, similarity=float(similarity), notes=notes
        )
        db.add(record)
        db.commit()
        db.refresh(record)
        return record, True


def serialize(record: Attendance, user: User | None = None) -> dict:
    user = user or record.user
    return {
        "id": record.id,
        "user_id": record.user_id,
        "user_name": user.name if user else "Unknown",
        "employee_id": user.employee_id if user else None,
        "timestamp": to_iso(record.timestamp),
        "check_type": record.check_type,
        "similarity": round(record.similarity, 4),
        "notes": record.notes,
    }
