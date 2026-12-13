"""Company work schedule, approved employee leave, and company holidays."""

from datetime import date, datetime, time

from sqlalchemy import JSON, Date, DateTime, ForeignKey, Integer, String, Time
from sqlalchemy.orm import Mapped, mapped_column

from app.core.time_utils import utcnow
from app.db.database import Base

DEFAULT_WORK_DAYS = [0, 1, 2, 5, 6]
DEFAULT_START_TIME = time(8, 0)
DEFAULT_END_TIME = time(14, 0)


class CalendarSettings(Base):
    __tablename__ = "calendar_settings"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, default=1)
    work_days: Mapped[list[int]] = mapped_column(
        JSON, default=lambda: DEFAULT_WORK_DAYS.copy(), nullable=False
    )
    start_time: Mapped[time] = mapped_column(Time, default=DEFAULT_START_TIME, nullable=False)
    end_time: Mapped[time] = mapped_column(Time, default=DEFAULT_END_TIME, nullable=False)
    updated_at: Mapped[datetime] = mapped_column(DateTime, default=utcnow, nullable=False)
    updated_by_admin_id: Mapped[int | None] = mapped_column(
        ForeignKey("admin_accounts.id", ondelete="SET NULL"), nullable=True
    )


class EmployeeLeave(Base):
    __tablename__ = "employee_leaves"

    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    user_id: Mapped[int] = mapped_column(
        ForeignKey("users.id", ondelete="CASCADE"), nullable=False, index=True
    )
    start_date: Mapped[date] = mapped_column(Date, nullable=False, index=True)
    end_date: Mapped[date] = mapped_column(Date, nullable=False, index=True)
    created_at: Mapped[datetime] = mapped_column(DateTime, default=utcnow, nullable=False)
    created_by_admin_id: Mapped[int | None] = mapped_column(
        ForeignKey("admin_accounts.id", ondelete="SET NULL"), nullable=True
    )


class CompanyHoliday(Base):
    __tablename__ = "company_holidays"

    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    holiday_date: Mapped[date] = mapped_column(Date, unique=True, nullable=False, index=True)
    name: Mapped[str] = mapped_column(String(100), nullable=False)
    created_at: Mapped[datetime] = mapped_column(DateTime, default=utcnow, nullable=False)
    created_by_admin_id: Mapped[int | None] = mapped_column(
        ForeignKey("admin_accounts.id", ondelete="SET NULL"), nullable=True
    )
