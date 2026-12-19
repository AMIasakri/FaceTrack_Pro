"""
FaceTrack Pro - Pydantic request schemas.
"""

import re
from datetime import date, time
from typing import Literal

from pydantic import BaseModel, EmailStr, Field, field_validator, model_validator

_EMPLOYEE_ID_RE = re.compile(r"^[A-Za-z0-9._\-/]{1,50}$")


def _clean_name(value: str) -> str:
    value = " ".join(value.split())
    if not 2 <= len(value) <= 100:
        raise ValueError("Name must be 2-100 characters")
    return value


def _clean_employee_id(value: str | None) -> str | None:
    if value is None:
        return None
    value = value.strip()
    if not value:
        return None
    if not _EMPLOYEE_ID_RE.match(value):
        raise ValueError("Employee ID may only contain letters, digits and . _ - /")
    return value


class LoginRequest(BaseModel):
    email: str = Field(min_length=3, max_length=255)
    password: str = Field(min_length=1, max_length=256)
    mfa_code: str | None = Field(default=None, min_length=6, max_length=6)


class MfaSetupRequest(BaseModel):
    email: str = Field(min_length=3, max_length=255)
    password: str = Field(min_length=1, max_length=256)


class MfaConfirmRequest(BaseModel):
    email: str = Field(min_length=3, max_length=255)
    password: str = Field(min_length=1, max_length=256)
    code: str = Field(min_length=6, max_length=6)


class AdminCreate(BaseModel):
    email: EmailStr
    display_name: str
    password: str = Field(min_length=12, max_length=256)
    role: Literal["owner", "hr", "auditor"]

    _display_name = field_validator("display_name")(_clean_name)


class AdminUpdate(BaseModel):
    display_name: str | None = None
    role: Literal["owner", "hr", "auditor"] | None = None
    is_active: bool | None = None

    @field_validator("display_name")
    @classmethod
    def _display_name(cls, value):
        return None if value is None else _clean_name(value)


class PasswordChange(BaseModel):
    current_password: str = Field(min_length=1, max_length=256)
    new_password: str = Field(min_length=12, max_length=256)


class SignupRequest(BaseModel):
    name: str
    email: EmailStr | None = None
    employee_id: str | None = None
    token: str = Field(min_length=10, max_length=200)

    _name = field_validator("name")(_clean_name)
    _employee_id = field_validator("employee_id")(_clean_employee_id)

    @field_validator("email", mode="before")
    @classmethod
    def _blank_email(cls, value):
        return None if isinstance(value, str) and not value.strip() else value


class UserUpdate(BaseModel):
    name: str | None = None
    email: EmailStr | None = None
    employee_id: str | None = None
    is_active: bool | None = None

    @field_validator("name")
    @classmethod
    def _name(cls, value):
        return None if value is None else _clean_name(value)

    _employee_id = field_validator("employee_id")(_clean_employee_id)


class EmployeeLeaveCreate(BaseModel):
    user_id: int = Field(gt=0)
    start_date: date
    end_date: date

    @model_validator(mode="after")
    def _valid_range(self):
        if self.end_date < self.start_date:
            raise ValueError("End date must be on or after the start date")
        if (self.end_date - self.start_date).days > 365:
            raise ValueError("Leave period cannot exceed 366 calendar days")
        return self


class CompanyHolidayCreate(BaseModel):
    holiday_date: date
    name: str = Field(min_length=2, max_length=100)

    @field_validator("name")
    @classmethod
    def _clean_holiday_name(cls, value: str) -> str:
        value = " ".join(value.split())
        if not 2 <= len(value) <= 100:
            raise ValueError("Holiday name must be 2-100 characters")
        return value


class CalendarSettingsUpdate(BaseModel):
    work_days: list[int] = Field(min_length=1, max_length=7)
    start_time: time
    end_time: time

    @field_validator("work_days")
    @classmethod
    def _valid_work_days(cls, value: list[int]) -> list[int]:
        if any(day < 0 or day > 6 for day in value):
            raise ValueError("Work days must use weekday numbers from 0 to 6")
        if len(set(value)) != len(value):
            raise ValueError("Work days cannot contain duplicates")
        return sorted(value)

    @field_validator("start_time", "end_time")
    @classmethod
    def _minute_precision(cls, value: time) -> time:
        if value.second or value.microsecond:
            raise ValueError("Work schedule times must use whole minutes")
        return value

    @model_validator(mode="after")
    def _valid_work_hours(self):
        if self.end_time <= self.start_time:
            raise ValueError("End time must be after start time")
        return self
