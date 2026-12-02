from __future__ import annotations

import re
from datetime import datetime
from typing import Literal

from pydantic import EmailStr, Field, field_validator, model_validator

from app.schemas.common import ORMModel, StrictModel

Role = Literal["admin", "professor", "student"]


def validate_password(value: str) -> str:
    password_bytes = len(value.encode("utf-8"))
    if password_bytes < 8 or password_bytes > 72:
        raise ValueError("password must be between 8 and 72 bytes")
    if not re.search(r"[A-Z]", value) or not re.search(r"[a-z]", value) or not re.search(r"\d", value):
        raise ValueError("password must contain uppercase, lowercase, and numeric characters")
    return value


class RegisterIn(StrictModel):
    email: EmailStr
    password: str
    full_name: str = Field(min_length=2, max_length=150)
    university_id: str = Field(min_length=3, max_length=50)
    department_id: str | None = None
    program: str | None = Field(default=None, max_length=120)
    year_level: int | None = Field(default=None, ge=1, le=8)

    @field_validator("password")
    @classmethod
    def check_password(cls, value: str) -> str:
        return validate_password(value)


class ProfessorRegisterIn(StrictModel):
    email: EmailStr
    password: str
    full_name: str = Field(min_length=2, max_length=150)
    employee_id: str = Field(min_length=3, max_length=50)
    department_id: str | None = None
    title: str | None = Field(default=None, max_length=50)
    office: str | None = Field(default=None, max_length=80)

    @field_validator("password")
    @classmethod
    def check_password(cls, value: str) -> str:
        return validate_password(value)


class LoginIn(StrictModel):
    email: EmailStr
    password: str = Field(min_length=1, max_length=72)


class ChangePasswordIn(StrictModel):
    current_password: str = Field(min_length=1, max_length=72)
    new_password: str

    @field_validator("new_password")
    @classmethod
    def check_new_password(cls, value: str) -> str:
        return validate_password(value)

    @model_validator(mode="after")
    def passwords_must_differ(self) -> ChangePasswordIn:
        if self.current_password == self.new_password:
            raise ValueError("new password must differ from current password")
        return self


class AccessTokenOut(StrictModel):
    access_token: str
    token_type: Literal["bearer"] = "bearer"
    expires_in: int


class UserOut(ORMModel):
    id: str
    email: EmailStr
    full_name: str
    role: Role
    is_active: bool
    must_change_password: bool = False
    phone: str | None
    created_at: datetime


class MeOut(UserOut):
    university_id: str | None = None
    program: str | None = None
    year_level: int | None = None
    section: str | None = None
    employee_id: str | None = None
    department_id: str | None = None
    department_name: str | None = None


class AuthOut(AccessTokenOut):
    user: MeOut


class PublicDepartmentOut(ORMModel):
    id: str
    name: str
    code: str


class RegistrationOptionsOut(StrictModel):
    departments: list[PublicDepartmentOut]


InviteStatus = Literal["pending", "used", "revoked", "expired"]


class InviteDetailsOut(StrictModel):
    full_name: str
    email: EmailStr
    university_id: str
    program: str | None
    year_level: int | None
    department_id: str | None
    department_name: str | None
    expires_at: datetime


class InviteOut(ORMModel):
    id: str
    full_name: str
    email: EmailStr
    university_id: str
    department_id: str | None
    department_name: str | None
    program: str | None
    year_level: int | None
    status: InviteStatus
    expires_at: datetime
    created_at: datetime
    used_at: datetime | None
    revoked_at: datetime | None


class InviteCreatedOut(InviteOut):
    token: str
    url: str


class InviteRegisterIn(StrictModel):
    token: str = Field(min_length=20, max_length=128)
    password: str

    @field_validator("password")
    @classmethod
    def check_password(cls, value: str) -> str:
        return validate_password(value)
