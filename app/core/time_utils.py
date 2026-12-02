"""
FaceTrack Pro - Time helpers.

All timestamps are stored as naive UTC datetimes (SQLite has no timezone support)
and converted to the configured TIMEZONE only for "day" boundaries and exports.
"""

from datetime import UTC, date, datetime, timedelta
from zoneinfo import ZoneInfo

from app.config import settings


def utcnow() -> datetime:
    """Current time as a naive UTC datetime."""
    return datetime.now(UTC).replace(tzinfo=None)


def to_iso(value: datetime | None) -> str | None:
    """Serialize a naive-UTC datetime as ISO-8601 with a trailing Z."""
    return None if value is None else value.isoformat(timespec="seconds") + "Z"


def local_tz() -> ZoneInfo:
    return ZoneInfo(settings.TIMEZONE)


def to_local(value: datetime) -> datetime:
    """Naive UTC -> aware local datetime."""
    return value.replace(tzinfo=UTC).astimezone(local_tz())


def local_day_bounds(day: date) -> tuple[datetime, datetime]:
    """[start, end) of a local calendar day, expressed as naive UTC datetimes."""
    start_local = datetime(day.year, day.month, day.day, tzinfo=local_tz())
    end_local = start_local + timedelta(days=1)
    return (
        start_local.astimezone(UTC).replace(tzinfo=None),
        end_local.astimezone(UTC).replace(tzinfo=None),
    )


def local_today() -> date:
    return datetime.now(local_tz()).date()
