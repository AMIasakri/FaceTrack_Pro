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
from sqlalchemy.orm import Session, joinedload

from app.api.deps import DbSession, HrUser, OwnerUser, StaffUser, require_admin
from app.config import settings
from app.core.security import hash_password
from app.core.time_utils import local_day_bounds, local_today, to_iso, to_local, utcnow
from app.models.admin_account import AdminAccount, AuditLog
from app.models.attendance import Attendance
from app.models.calendar import (
    DEFAULT_END_TIME,
    DEFAULT_START_TIME,
    DEFAULT_WORK_DAYS,
    CalendarSettings,
    CompanyHoliday,
    EmployeeLeave,
)
from app.models.user import User
from app.schemas import (
    AdminCreate,
    AdminUpdate,
    CalendarSettingsUpdate,
    CompanyHolidayCreate,
    EmployeeLeaveCreate,
    UserUpdate,
)
from app.services.admin_accounts import add_audit_event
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
        "is_archived": user.archived_at is not None,
        "archived_at": to_iso(user.archived_at),
        "has_photo": has_photo(user.id),
        "created_at": to_iso(user.created_at),
    }


def _audit_actor(db: Session, admin_id: int) -> AdminAccount:
    actor = db.get(AdminAccount, admin_id)
    if actor is None:
        raise HTTPException(status_code=401, detail="Not authenticated")
    return actor


# ------------------------------------------------------------------- calendar
def _calendar_settings_dict(settings: CalendarSettings | None) -> dict:
    if settings is None:
        work_days = DEFAULT_WORK_DAYS
        start_time = DEFAULT_START_TIME
        end_time = DEFAULT_END_TIME
    else:
        work_days = settings.work_days
        start_time = settings.start_time
        end_time = settings.end_time
    return {
        "work_days": work_days,
        "start_time": start_time.isoformat(timespec="minutes"),
        "end_time": end_time.isoformat(timespec="minutes"),
    }


@router.get("/calendar")
def get_calendar(
    db: DbSession,
    _admin: HrUser,
    start_date: date,
    end_date: date,
):
    """Return company leave and holiday entries for a bounded calendar range."""
    if end_date < start_date:
        raise HTTPException(status_code=422, detail="End date must be on or after start date")
    if (end_date - start_date).days > 365:
        raise HTTPException(status_code=422, detail="Calendar range cannot exceed 366 days")

    leaves = db.execute(
        select(EmployeeLeave, User.name, User.employee_id)
        .join(User, EmployeeLeave.user_id == User.id)
        .where(
            EmployeeLeave.start_date <= end_date,
            EmployeeLeave.end_date >= start_date,
        )
        .order_by(EmployeeLeave.start_date, User.name, EmployeeLeave.id)
    ).all()
    holidays = db.scalars(
        select(CompanyHoliday)
        .where(
            CompanyHoliday.holiday_date >= start_date,
            CompanyHoliday.holiday_date <= end_date,
        )
        .order_by(CompanyHoliday.holiday_date, CompanyHoliday.name)
    ).all()
    return {
        "settings": _calendar_settings_dict(db.get(CalendarSettings, 1)),
        "timezone": settings.TIMEZONE,
        "leaves": [
            {
                "id": leave.id,
                "user_id": leave.user_id,
                "user_name": user_name,
                "employee_id": employee_id,
                "start_date": leave.start_date.isoformat(),
                "end_date": leave.end_date.isoformat(),
            }
            for leave, user_name, employee_id in leaves
        ],
        "holidays": [
            {
                "id": holiday.id,
                "holiday_date": holiday.holiday_date.isoformat(),
                "name": holiday.name,
            }
            for holiday in holidays
        ],
    }


@router.get("/calendar/employees")
def search_calendar_employees(
    db: DbSession,
    _admin: HrUser,
    q: Annotated[str, Query(min_length=1, max_length=100)],
):
    """Search active employees for the HR leave-entry form."""
    query = q.strip()
    if not query:
        return {"employees": []}
    employees = db.scalars(
        select(User)
        .where(
            User.is_active.is_(True),
            User.archived_at.is_(None),
            or_(
                User.name.icontains(query, autoescape=True),
                User.email.icontains(query, autoescape=True),
                User.employee_id.icontains(query, autoescape=True),
            ),
        )
        .order_by(User.name, User.id)
        .limit(25)
    ).all()
    return {
        "employees": [
            {
                "id": employee.id,
                "name": employee.name,
                "employee_id": employee.employee_id,
            }
            for employee in employees
        ]
    }


@router.put("/calendar/settings")
def update_calendar_settings(
    body: CalendarSettingsUpdate,
    db: DbSession,
    admin: HrUser,
):
    settings_row = db.get(CalendarSettings, 1)
    if settings_row is None:
        settings_row = CalendarSettings(id=1)
        db.add(settings_row)
    settings_row.work_days = body.work_days
    settings_row.start_time = body.start_time
    settings_row.end_time = body.end_time
    settings_row.updated_at = utcnow()
    settings_row.updated_by_admin_id = admin.id
    add_audit_event(
        db,
        _audit_actor(db, admin.id),
        "calendar.settings_updated",
        "calendar",
        "settings",
        {
            "work_days": body.work_days,
            "start_time": body.start_time.isoformat(timespec="minutes"),
            "end_time": body.end_time.isoformat(timespec="minutes"),
        },
    )
    db.commit()
    return _calendar_settings_dict(settings_row)


@router.post("/calendar/leaves", status_code=201)
def create_employee_leave(
    body: EmployeeLeaveCreate,
    db: DbSession,
    admin: HrUser,
):
    user = _get_user(db, body.user_id)
    if user.archived_at is not None:
        raise HTTPException(status_code=409, detail="Archived employees cannot receive new leave")
    if not user.is_active:
        raise HTTPException(status_code=409, detail="Inactive employees cannot receive new leave")
    overlap = db.scalar(
        select(EmployeeLeave.id).where(
            EmployeeLeave.user_id == user.id,
            EmployeeLeave.start_date <= body.end_date,
            EmployeeLeave.end_date >= body.start_date,
        )
    )
    if overlap is not None:
        raise HTTPException(status_code=409, detail="Leave dates overlap an existing entry")

    leave = EmployeeLeave(
        user_id=user.id,
        start_date=body.start_date,
        end_date=body.end_date,
        created_by_admin_id=admin.id,
    )
    db.add(leave)
    db.flush()
    add_audit_event(
        db,
        _audit_actor(db, admin.id),
        "calendar.leave_created",
        "employee_leave",
        leave.id,
        {
            "user_id": user.id,
            "start_date": leave.start_date.isoformat(),
            "end_date": leave.end_date.isoformat(),
        },
    )
    db.commit()
    return {
        "id": leave.id,
        "user_id": user.id,
        "user_name": user.name,
        "employee_id": user.employee_id,
        "start_date": leave.start_date.isoformat(),
        "end_date": leave.end_date.isoformat(),
    }


@router.delete("/calendar/leaves/{leave_id}", status_code=204)
def delete_employee_leave(leave_id: int, db: DbSession, admin: HrUser):
    leave = db.get(EmployeeLeave, leave_id)
    if leave is None:
        raise HTTPException(status_code=404, detail="Leave entry not found")
    add_audit_event(
        db,
        _audit_actor(db, admin.id),
        "calendar.leave_deleted",
        "employee_leave",
        leave.id,
        {"user_id": leave.user_id},
    )
    db.delete(leave)
    db.commit()
    return Response(status_code=204)


@router.post("/calendar/holidays", status_code=201)
def create_company_holiday(
    body: CompanyHolidayCreate,
    db: DbSession,
    admin: HrUser,
):
    holiday = CompanyHoliday(
        holiday_date=body.holiday_date,
        name=body.name,
        created_by_admin_id=admin.id,
    )
    db.add(holiday)
    try:
        db.flush()
    except IntegrityError:
        db.rollback()
        raise HTTPException(
            status_code=409, detail="A holiday already exists for this date"
        ) from None
    add_audit_event(
        db,
        _audit_actor(db, admin.id),
        "calendar.holiday_created",
        "company_holiday",
        holiday.id,
        {"holiday_date": holiday.holiday_date.isoformat()},
    )
    db.commit()
    return {
        "id": holiday.id,
        "holiday_date": holiday.holiday_date.isoformat(),
        "name": holiday.name,
    }


@router.delete("/calendar/holidays/{holiday_id}", status_code=204)
def delete_company_holiday(holiday_id: int, db: DbSession, admin: HrUser):
    holiday = db.get(CompanyHoliday, holiday_id)
    if holiday is None:
        raise HTTPException(status_code=404, detail="Company holiday not found")
    add_audit_event(
        db,
        _audit_actor(db, admin.id),
        "calendar.holiday_deleted",
        "company_holiday",
        holiday.id,
        {"holiday_date": holiday.holiday_date.isoformat()},
    )
    db.delete(holiday)
    db.commit()
    return Response(status_code=204)


# ------------------------------------------------------------------- stats
@router.get("/stats")
def get_stats(db: DbSession, _admin: StaffUser):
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
    active = db.scalar(select(func.count(User.id)).where(User.is_active.is_(True))) or 0
    pending = (
        db.scalar(
            select(func.count(User.id)).where(User.is_active.is_(False), User.archived_at.is_(None))
        )
        or 0
    )

    return {
        "total_users": active,  # kept for backwards compatibility: active users
        "active_users": active,
        "pending_users": pending,
        "today_attendance": daily[-1]["count"],
        "present_today": present_today or 0,
        "week_attendance": sum(d["count"] for d in daily),
        "daily": daily,
    }


# ------------------------------------------------------------------- users
@router.get("/users")
def list_users(
    db: DbSession,
    _admin: StaffUser,
    status: Annotated[str, Query(pattern="^(all|active|inactive|archived)$")] = "all",
    q: Annotated[str | None, Query(max_length=100)] = None,
    page: PageParam = 1,
    page_size: PageSizeParam = 20,
):
    """List users with search, status filter and pagination."""
    stmt: Select = select(User)
    if status == "active":
        stmt = stmt.where(User.is_active.is_(True))
    elif status == "inactive":
        stmt = stmt.where(User.is_active.is_(False), User.archived_at.is_(None))
    elif status == "archived":
        stmt = stmt.where(User.archived_at.is_not(None))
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
def update_user(user_id: int, body: UserUpdate, db: DbSession, admin: HrUser):
    """Approve / deactivate a user or edit name, e-mail and employee ID."""
    user = _get_user(db, user_id)
    if user.archived_at is not None and body.is_active is True:
        raise HTTPException(status_code=409, detail="Archived users cannot be reactivated")
    for field, value in body.model_dump(exclude_unset=True).items():
        if field == "email" and value is not None:
            value = str(value).lower()
        if field == "name" and value is None:
            continue
        setattr(user, field, value)
    add_audit_event(
        db,
        _audit_actor(db, admin.id),
        "user.updated",
        "user",
        user.id,
        {"fields": sorted(body.model_dump(exclude_unset=True))},
    )
    try:
        db.commit()
    except IntegrityError:
        db.rollback()
        raise HTTPException(
            status_code=409, detail="E-mail or employee ID is already in use"
        ) from None
    db.refresh(user)
    return _user_dict(user)


@router.post("/users/{user_id}/archive", status_code=204)
def archive_user(user_id: int, db: DbSession, admin: HrUser):
    """Remove biometric data while preserving the user's identity and attendance history."""
    user = _get_user(db, user_id)
    if user.archived_at is not None:
        raise HTTPException(status_code=409, detail="User is already archived")

    delete_photo(user_id)
    user.embedding = None
    user.is_active = False
    user.archived_at = utcnow()
    add_audit_event(
        db,
        _audit_actor(db, admin.id),
        "user.archived",
        "user",
        user.id,
    )
    db.commit()
    return Response(status_code=204)


@router.delete("/users/{user_id}", status_code=204)
def delete_user(user_id: int, db: DbSession, admin: HrUser):
    """Permanently delete a user, their face embedding and their attendance history."""
    user = _get_user(db, user_id)
    delete_photo(user_id)
    add_audit_event(
        db,
        _audit_actor(db, admin.id),
        "user.deleted",
        "user",
        user.id,
    )
    db.delete(user)
    db.commit()
    return Response(status_code=204)


@router.get("/users/{user_id}/photo")
def get_user_photo(user_id: int, db: DbSession, _admin: HrUser):
    """The photo the user registered with (admin only, never cached)."""
    _get_user(db, user_id)
    path = photo_path(user_id)
    if not path.is_file():
        raise HTTPException(status_code=404, detail="No photo stored for this user")
    add_audit_event(
        db,
        _audit_actor(db, _admin.id),
        "user.photo_viewed",
        "user",
        user_id,
    )
    db.commit()
    return FileResponse(path, media_type="image/jpeg", headers={"Cache-Control": "no-store"})


@router.delete("/users/{user_id}/photo", status_code=204)
def delete_user_photo(user_id: int, db: DbSession, admin: HrUser):
    """Remove only the photo (the face embedding and the account stay)."""
    _get_user(db, user_id)
    delete_photo(user_id)
    add_audit_event(
        db,
        _audit_actor(db, admin.id),
        "user.photo_deleted",
        "user",
        user_id,
    )
    db.commit()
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
    _admin: StaffUser,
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
    _admin: StaffUser,
    date_from: date | None = None,
    date_to: date | None = None,
    user_id: int | None = None,
    check_type: str | None = None,
):
    """Download the filtered attendance records as CSV (times in the configured TIMEZONE)."""
    stmt = _attendance_query(date_from, date_to, user_id, check_type)
    rows = db.scalars(stmt.order_by(Attendance.timestamp.desc()).limit(50_000)).all()
    add_audit_event(
        db,
        _audit_actor(db, _admin.id),
        "attendance.exported",
        "attendance",
        details={
            "date_from": date_from.isoformat() if date_from else None,
            "date_to": date_to.isoformat() if date_to else None,
            "user_id": user_id,
            "check_type": check_type,
            "row_count": len(rows),
        },
    )
    db.commit()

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
def delete_attendance(record_id: int, db: DbSession, admin: HrUser):
    record = db.get(Attendance, record_id)
    if record is None:
        raise HTTPException(status_code=404, detail="Record not found")
    add_audit_event(
        db,
        _audit_actor(db, admin.id),
        "attendance.deleted",
        "attendance",
        record_id,
    )
    db.delete(record)
    db.commit()
    return Response(status_code=204)


def _admin_account_dict(account: AdminAccount) -> dict:
    return {
        "id": account.id,
        "email": account.email,
        "display_name": account.display_name,
        "role": account.role,
        "is_active": account.is_active,
        "must_change_password": account.must_change_password,
        "created_at": to_iso(account.created_at),
        "last_login_at": to_iso(account.last_login_at),
    }


@router.get("/admin-accounts")
def list_admin_accounts(db: DbSession, _admin: OwnerUser):
    accounts = db.scalars(select(AdminAccount).order_by(AdminAccount.id)).all()
    return {"accounts": [_admin_account_dict(account) for account in accounts]}


@router.post("/admin-accounts", status_code=201)
def create_admin_account(body: AdminCreate, db: DbSession, admin: OwnerUser):
    account = AdminAccount(
        email=str(body.email).strip().lower(),
        display_name=body.display_name,
        password_hash=hash_password(body.password),
        role=body.role,
        is_active=True,
        must_change_password=True,
    )
    db.add(account)
    try:
        db.flush()
    except IntegrityError:
        db.rollback()
        raise HTTPException(
            status_code=409, detail="An admin with this e-mail already exists"
        ) from None
    add_audit_event(
        db,
        _audit_actor(db, admin.id),
        "admin_account.created",
        "admin_account",
        account.id,
        {"role": account.role},
    )
    db.commit()
    db.refresh(account)
    return _admin_account_dict(account)


@router.patch("/admin-accounts/{account_id}")
def update_admin_account(account_id: int, body: AdminUpdate, db: DbSession, admin: OwnerUser):
    account = db.get(AdminAccount, account_id)
    if account is None:
        raise HTTPException(status_code=404, detail="Admin account not found")

    requested_changes = body.model_dump(exclude_unset=True, exclude_none=True)
    changes = {
        field: value
        for field, value in requested_changes.items()
        if getattr(account, field) != value
    }
    if not changes:
        return _admin_account_dict(account)
    if account.id == admin.id and changes.get("is_active") is False:
        raise HTTPException(status_code=409, detail="You cannot disable your own account")

    becomes_inactive_owner = account.role == "owner" and (
        changes.get("role", account.role) != "owner" or changes.get("is_active") is False
    )
    if becomes_inactive_owner:
        active_owners = (
            db.scalar(
                select(func.count(AdminAccount.id)).where(
                    AdminAccount.role == "owner", AdminAccount.is_active.is_(True)
                )
            )
            or 0
        )
        if active_owners <= 1:
            raise HTTPException(status_code=409, detail="At least one active Owner is required")

    for field, value in changes.items():
        setattr(account, field, value)
    if "role" in changes or "is_active" in changes:
        account.token_version += 1
    actor = _audit_actor(db, admin.id)
    add_audit_event(
        db,
        actor,
        "admin_account.updated",
        "admin_account",
        account.id,
        {"fields": sorted(changes)},
    )
    db.commit()
    db.refresh(account)
    return _admin_account_dict(account)


@router.get("/audit-logs")
def list_audit_logs(
    db: DbSession,
    _admin: OwnerUser,
    page: PageParam = 1,
    page_size: PageSizeParam = 50,
):
    total = db.scalar(select(func.count(AuditLog.id))) or 0
    rows = db.scalars(
        select(AuditLog)
        .order_by(AuditLog.created_at.desc(), AuditLog.id.desc())
        .offset((page - 1) * page_size)
        .limit(page_size)
    ).all()
    return {
        "count": total,
        "page": page,
        "page_size": page_size,
        "events": [
            {
                "id": row.id,
                "actor_email": row.actor_email,
                "action": row.action,
                "target_type": row.target_type,
                "target_id": row.target_id,
                "details": row.details,
                "created_at": to_iso(row.created_at),
            }
            for row in rows
        ],
    }
