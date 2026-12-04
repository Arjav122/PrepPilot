"""Request and response bodies."""

from datetime import datetime
from typing import Annotated, Literal
from uuid import UUID

from pydantic import AfterValidator, BaseModel, ConfigDict, EmailStr, Field, StringConstraints


class RequestBody(BaseModel):
    """Unknown fields are an error, so typos and unexpected input are noticed."""

    model_config = ConfigDict(extra="forbid")


class ResponseBody(BaseModel):
    model_config = ConfigDict(from_attributes=True)


Email = Annotated[EmailStr, Field(max_length=320), AfterValidator(str.lower)]
# The upper limit stops someone from making the server hash megabytes.
Password = Annotated[str, Field(min_length=8, max_length=128)]
FullName = Annotated[str, StringConstraints(strip_whitespace=True, min_length=1, max_length=120)]

# --- Auth ---


class RegisterRequest(RequestBody):
    email: Email
    password: Password
    full_name: FullName


class LoginRequest(RequestBody):
    email: Email
    password: Annotated[str, Field(max_length=128)]


class RefreshRequest(RequestBody):
    refresh_token: str


class ForgotPasswordRequest(RequestBody):
    email: Email


class ResetPasswordRequest(RequestBody):
    token: str
    new_password: Password


class TokenPair(ResponseBody):
    access_token: str
    refresh_token: str
    token_type: Literal["bearer"] = "bearer"  # noqa: S105  (the scheme, not a secret)


class Message(ResponseBody):
    detail: str


# --- Users ---


class UserOut(ResponseBody):
    id: UUID
    email: str
    full_name: str
    role: Literal["user", "admin"]
    created_at: datetime


class UserUpdate(RequestBody):
    full_name: FullName


class PasswordChange(RequestBody):
    current_password: Annotated[str, Field(max_length=128)]
    new_password: Password


# --- System ---


class Health(ResponseBody):
    status: Literal["ok"] = "ok"


class Readiness(ResponseBody):
    ready: bool
    checks: dict[str, bool]
