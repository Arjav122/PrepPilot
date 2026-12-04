"""Request and response bodies."""

from datetime import datetime
from typing import Annotated, Literal
from uuid import UUID

from pydantic import (
    AfterValidator,
    BaseModel,
    ConfigDict,
    EmailStr,
    Field,
    StringConstraints,
    field_validator,
)


class RequestBody(BaseModel):
    """Unknown fields are an error, so typos and unexpected input are noticed."""

    model_config = ConfigDict(extra="forbid")

    @field_validator("*")
    @classmethod
    def _no_nul(cls, value: object) -> object:
        if isinstance(value, str) and "\x00" in value:
            raise ValueError("must not contain NUL characters")  # Postgres cannot store them
        return value


class ResponseBody(BaseModel):
    model_config = ConfigDict(from_attributes=True)


class PageOut[T](ResponseBody):
    items: list[T]
    total: int
    limit: int
    offset: int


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


# --- Resumes, job descriptions, matches ---


def _clean_list(values: list[str]) -> list[str]:
    """Trim, drop empty entries and repeats (ignoring case), keep the order."""
    unique: dict[str, str] = {}
    for value in values:
        if name := value.strip():
            unique.setdefault(name.lower(), name)
    return list(unique.values())[:100]


SkillList = Annotated[list[str], AfterValidator(_clean_list)]


# The language model fills these, so each field says what belongs in it.
class Project(BaseModel):
    name: str
    stack: SkillList = Field(description="Technologies used, one per entry")
    summary: str = Field(description="What it does and what the candidate did, 1-2 sentences")


class Experience(BaseModel):
    company: str
    role: str
    duration: str = Field(description="As written, empty if not stated")
    summary: str


class Education(BaseModel):
    institution: str
    degree: str
    year: str = Field(description="As written, empty if not stated")


class ParsedResume(BaseModel):
    skills: SkillList
    projects: list[Project]
    experience: list[Experience]
    education: list[Education]


class ParsedJob(BaseModel):
    title: str
    required_skills: SkillList
    nice_to_have_skills: SkillList


class ResumeSummary(ResponseBody):
    id: UUID
    file_name: str
    created_at: datetime


class ResumeOut(ResumeSummary):
    raw_text: str
    parsed: ParsedResume


Title = Annotated[str, StringConstraints(strip_whitespace=True, min_length=1, max_length=200)]


class JobCreate(RequestBody):
    raw_text: Annotated[
        str, StringConstraints(strip_whitespace=True, min_length=50, max_length=15_000)
    ]
    title: Title | None = Field(None, description="Taken from the text if left out")
    company: Title | None = None


class JobSummary(ResponseBody):
    id: UUID
    title: str
    company: str | None
    created_at: datetime


class JobOut(JobSummary):
    raw_text: str
    parsed: ParsedJob


class MatchCreate(RequestBody):
    resume_id: UUID
    jd_id: UUID


class MatchOut(ResponseBody):
    id: UUID
    resume_id: UUID
    jd_id: UUID
    score: int
    matched_skills: list[str]
    missing_skills: list[str]
    summary: str
    created_at: datetime


# --- System ---


class Health(ResponseBody):
    status: Literal["ok"] = "ok"


class Readiness(ResponseBody):
    ready: bool
    checks: dict[str, bool]
