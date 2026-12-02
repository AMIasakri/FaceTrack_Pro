"""
FaceTrack Pro - Admin API (all endpoints require an admin Bearer token).
"""

import csv
import io
from datetime import date, timedelta
from typing import Annotated

from fastapi import APIRouter, Depends, HTTPException, Query, Response
from fastapi.responses import FileResponse
from sqlalchemy import Select, func, or_, select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import joinedload

from app.api.deps import DbSession, require_admin
from app.core.time_utils import local_day_bounds, local_today, to_iso, to_local
from app.models.attendance import Attendance
from app.models.user import User
from app.schemas import UserUpdate
from app.services.attendance import CHECK_TYPES, serialize
from app.services.photos import delete_photo, has_photo, photo_path

router = APIRouter(prefix="/api/v1/admin", tags=["admin"], dependencies=[Depends(require_admin)])

PageParam = Annotated[int, Query(ge=1)]
PageSizeParam = Annotated[int, Query(ge=1, le=100)]


def _user_dict(user: User) -> dict:
    return {
        "id": user.id,
        "name": user.name,
        "email": user.email,
        "employee_id": user.employee_id,
        "is_active": user.is_active,
        "has_photo": has_photo(user.id),
        "created_at": to_iso(user.created_at),
    }


# ------------------------------------------------------------------- stats
@router.get("/stats")
def get_stats(db: DbSession):
    """Dashboard statistics (days are local calendar days in the configured TIMEZONE)."""
    today = local_today()
    today_start, today_end = local_day_bounds(today)

    def count_between(start, end) -> int:
        return (
            db.scalar(
                select(func.count(Attendance.id)).where(
                    Attendance.timestamp >= start, Attendance.timestamp < end
                )
            )
            or 0
        )

    daily = []
    for offset in range(6, -1, -1):
        day = today - timedelta(days=offset)
        start, end = local_day_bounds(day)
        daily.append({"date": day.isoformat(), "count": count_between(start, end)})

    present_today = db.scalar(
        select(func.count(func.distinct(Attendance.user_id))).where(
            Attendance.check_type == "check_in",
            Attendance.timestamp >= today_start,
            Attendance.timestamp < today_end,
        )
    )
    total = db.scalar(select(func.count(User.id))) or 0
    active = db.scalar(select(func.count(User.id)).where(User.is_active.is_(True))) or 0

    return {
        "total_users": active,  # kept for backwards compatibility: active users
        "active_users": active,
        "pending_users": total - active,
        "today_attendance": daily[-1]["count"],
        "present_today": present_today or 0,
        "week_attendance": sum(d["count"] for d in daily),
        "daily": daily,
    }


# ------------------------------------------------------------------- users
@router.get("/users")
def list_users(
    db: DbSession,
    status: Annotated[str, Query(pattern="^(all|active|inactive)$")] = "all",
    q: Annotated[str | None, Query(max_length=100)] = None,
    page: PageParam = 1,
    page_size: PageSizeParam = 20,
):
    """List users with search, status filter and pagination."""
    stmt: Select = select(User)
    if status == "active":
        stmt = stmt.where(User.is_active.is_(True))
    elif status == "inactive":
        stmt = stmt.where(User.is_active.is_(False))
    if q:
        q = q.strip()
        stmt = stmt.where(
            or_(
                User.name.icontains(q, autoescape=True),
                User.email.icontains(q, autoescape=True),
                User.employee_id.icontains(q, autoescape=True),
            )
        )
    total = db.scalar(select(func.count()).select_from(stmt.subquery())) or 0
    users = db.scalars(
        stmt.order_by(User.id.desc()).offset((page - 1) * page_size).limit(page_size)
    ).all()
    return {
        "count": total,
        "page": page,
        "page_size": page_size,
        "users": [_user_dict(u) for u in users],
    }


def _get_user(db, user_id: int) -> User:
    user = db.get(User, user_id)
    if user is None:
        raise HTTPException(status_code=404, detail="User not found")
    return user  # type: ignore[no-any-return]


@router.patch("/users/{user_id}")
def update_user(user_id: int, body: UserUpdate, db: DbSession):
    """Approve / deactivate a user or edit name, e-mail and employee ID."""
    user = _get_user(db, user_id)
    for field, value in body.model_dump(exclude_unset=True).items():
        if field == "email" and value is not None:
            value = str(value).lower()
        if field == "name" and value is None:
            continue
        setattr(user, field, value)
    try:
        db.commit()
    except IntegrityError:
        db.rollback()
        raise HTTPException(
            status_code=409, detail="E-mail or employee ID is already in use"
        ) from None
    db.refresh(user)
    return _user_dict(user)


@router.delete("/users/{user_id}", status_code=204)
def delete_user(user_id: int, db: DbSession):
    """Permanently delete a user, their face embedding and their attendance history."""
    db.delete(_get_user(db, user_id))
    db.commit()
    delete_photo(user_id)
    return Response(status_code=204)


@router.get("/users/{user_id}/photo")
def get_user_photo(user_id: int, db: DbSession):
    """The photo the user registered with (admin only, never cached)."""
    _get_user(db, user_id)
    path = photo_path(user_id)
    if not path.is_file():
        raise HTTPException(status_code=404, detail="No photo stored for this user")
    return FileResponse(path, media_type="image/jpeg", headers={"Cache-Control": "no-store"})


@router.delete("/users/{user_id}/photo", status_code=204)
def delete_user_photo(user_id: int, db: DbSession):
    """Remove only the photo (the face embedding and the account stay)."""
    _get_user(db, user_id)
    delete_photo(user_id)
    return Response(status_code=204)


# -------------------------------------------------------------- attendance
def _attendance_query(
    date_from: date | None, date_to: date | None, user_id: int | None, check_type: str | None
) -> Select:
    stmt = select(Attendance).options(joinedload(Attendance.user))
    if date_from:
        stmt = stmt.where(Attendance.timestamp >= local_day_bounds(date_from)[0])
    if date_to:
        stmt = stmt.where(Attendance.timestamp < local_day_bounds(date_to)[1])
    if user_id:
        stmt = stmt.where(Attendance.user_id == user_id)
    if check_type:
        if check_type not in CHECK_TYPES:
            raise HTTPException(status_code=422, detail="Invalid check_type")
        stmt = stmt.where(Attendance.check_type == check_type)
    return stmt


@router.get("/attendance")
def list_attendance(
    db: DbSession,
    date_from: date | None = None,
    date_to: date | None = None,
    user_id: int | None = None,
    check_type: str | None = None,
    page: PageParam = 1,
    page_size: PageSizeParam = 20,
):
    """Attendance records (newest first) with filters and pagination."""
    stmt = _attendance_query(date_from, date_to, user_id, check_type)
    total = db.scalar(select(func.count()).select_from(stmt.order_by(None).subquery())) or 0
    rows = db.scalars(
        stmt.order_by(Attendance.timestamp.desc(), Attendance.id.desc())
        .offset((page - 1) * page_size)
        .limit(page_size)
    ).all()
    return {
        "count": total,
        "page": page,
        "page_size": page_size,
        "records": [serialize(r) for r in rows],
    }


def _csv_safe(value: object) -> str:
    """Neutralise spreadsheet formula injection (cells starting with = + - @)."""
    text = "" if value is None else str(value)
    return "'" + text if text[:1] in ("=", "+", "-", "@", "\t", "\r") else text


@router.get("/attendance/export.csv")
def export_attendance(
    db: DbSession,
    date_from: date | None = None,
    date_to: date | None = None,
    user_id: int | None = None,
    check_type: str | None = None,
):
    """Download the filtered attendance records as CSV (times in the configured TIMEZONE)."""
    stmt = _attendance_query(date_from, date_to, user_id, check_type)
    rows = db.scalars(stmt.order_by(Attendance.timestamp.desc()).limit(50_000)).all()

    buffer = io.StringIO()
    writer = csv.writer(buffer)
    writer.writerow(["id", "name", "employee_id", "local_time", "type", "similarity"])
    for r in rows:
        writer.writerow(
            [
                r.id,
                _csv_safe(r.user.name),
                _csv_safe(r.user.employee_id),
                to_local(r.timestamp).strftime("%Y-%m-%d %H:%M:%S"),
                r.check_type,
                f"{r.similarity:.4f}",
            ]
        )
    return Response(
        content="\ufeff" + buffer.getvalue(),  # BOM so Excel opens UTF-8 names correctly
        media_type="text/csv; charset=utf-8",
        headers={"Content-Disposition": 'attachment; filename="attendance.csv"'},
    )


@router.delete("/attendance/{record_id}", status_code=204)
def delete_attendance(record_id: int, db: DbSession):
    record = db.get(Attendance, record_id)
    if record is None:
        raise HTTPException(status_code=404, detail="Record not found")
    db.delete(record)
    db.commit()
    return Response(status_code=204)
