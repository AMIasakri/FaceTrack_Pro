"""
FaceTrack Pro - Pydantic request schemas.
"""

import re
from typing import Literal

from pydantic import BaseModel, EmailStr, Field, field_validator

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
