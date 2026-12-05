"""All database tables. Vectors live in Qdrant, everything else lives here."""

from datetime import datetime
from typing import Annotated, Any
from uuid import UUID, uuid4

from sqlalchemy import (
    CheckConstraint,
    DateTime,
    ForeignKey,
    Index,
    String,
    Text,
    UniqueConstraint,
    func,
)
from sqlalchemy.dialects.postgresql import ARRAY, JSONB
from sqlalchemy.dialects.postgresql import UUID as PG_UUID
from sqlalchemy.orm import Mapped, mapped_column

from app.db import Base

Json = dict[str, Any]

IdPk = Annotated[UUID, mapped_column(primary_key=True, default=uuid4)]
Timestamp = Annotated[datetime, mapped_column(DateTime(timezone=True))]
CreatedAt = Annotated[
    datetime, mapped_column(DateTime(timezone=True), server_default=func.now(), nullable=False)
]
# Every user-owned row disappears with its user.
OwnerId = Annotated[UUID, mapped_column(ForeignKey("users.id", ondelete="CASCADE"))]
JsonObject = Annotated[Json, mapped_column(JSONB(none_as_null=True))]
JsonList = Annotated[list[Any], mapped_column(JSONB(none_as_null=True))]
StringList = Annotated[list[str], mapped_column(ARRAY(Text))]


def one_of(column: str, *values: str) -> CheckConstraint:
    allowed = ", ".join(f"'{value}'" for value in values)
    return CheckConstraint(f"{column} IN ({allowed})", name=column)


def between(column: str, low: int, high: int) -> CheckConstraint:
    return CheckConstraint(f"{column} BETWEEN {low} AND {high}", name=column)


# --- Accounts ---

# Nobody can sign up with this ending: ".invalid" is reserved and our email check refuses it.
DEMO_DOMAIN = "demo.invalid"


class User(Base):
    __tablename__ = "users"
    __table_args__ = (
        one_of("role", "user", "admin"),
        CheckConstraint("email = lower(email)", name="email_lower"),
    )

    id: Mapped[IdPk]
    email: Mapped[str] = mapped_column(String(320), unique=True)
    full_name: Mapped[str] = mapped_column(String(120))
    password_hash: Mapped[str] = mapped_column(Text)
    role: Mapped[str] = mapped_column(String(10), default="user", server_default="user")
    is_active: Mapped[bool] = mapped_column(default=True, server_default="true")
    # Set by an admin. Without it the account can look around, but nothing that calls the AI.
    is_approved: Mapped[bool] = mapped_column(default=False, server_default="false")
    created_at: Mapped[CreatedAt]

    @property
    def is_demo(self) -> bool:
        return self.email.endswith(f"@{DEMO_DOMAIN}")

    @property
    def can_use_ai(self) -> bool:
        """The AI costs money per call, so only approved accounts and admins may use it."""
        return self.role == "admin" or (self.is_approved and not self.is_demo)


class RefreshToken(Base):
    __tablename__ = "refresh_tokens"

    jti: Mapped[IdPk]
    user_id: Mapped[OwnerId] = mapped_column(index=True)
    expires_at: Mapped[Timestamp]
    revoked_at: Mapped[Timestamp | None]


class PasswordReset(Base):
    __tablename__ = "password_resets"

    id: Mapped[IdPk]
    user_id: Mapped[OwnerId] = mapped_column(index=True)
    token_hash: Mapped[str] = mapped_column(String(64), unique=True)
    expires_at: Mapped[Timestamp]
    used_at: Mapped[Timestamp | None]


# --- Resume, job description, match ---


class Resume(Base):
    __tablename__ = "resumes"
    __table_args__ = (Index(None, "user_id", "created_at"),)

    id: Mapped[IdPk]
    user_id: Mapped[OwnerId]
    file_name: Mapped[str] = mapped_column(String(255))
    raw_text: Mapped[str] = mapped_column(Text)
    parsed: Mapped[JsonObject]
    created_at: Mapped[CreatedAt]


class JobDescription(Base):
    __tablename__ = "job_descriptions"
    __table_args__ = (Index(None, "user_id", "created_at"),)

    id: Mapped[IdPk]
    user_id: Mapped[OwnerId]
    title: Mapped[str] = mapped_column(String(200))
    company: Mapped[str | None] = mapped_column(String(200))
    raw_text: Mapped[str] = mapped_column(Text)
    parsed: Mapped[JsonObject]
    created_at: Mapped[CreatedAt]


class Match(Base):
    __tablename__ = "matches"
    __table_args__ = (UniqueConstraint("resume_id", "jd_id"), between("score", 0, 100))

    id: Mapped[IdPk]
    user_id: Mapped[OwnerId] = mapped_column(index=True)
    resume_id: Mapped[UUID] = mapped_column(ForeignKey("resumes.id", ondelete="CASCADE"))
    jd_id: Mapped[UUID] = mapped_column(
        ForeignKey("job_descriptions.id", ondelete="CASCADE"), index=True
    )
    score: Mapped[int]
    matched_skills: Mapped[StringList]
    missing_skills: Mapped[StringList]
    summary: Mapped[str] = mapped_column(Text)
    bullet_suggestions: Mapped[JsonList | None]
    created_at: Mapped[CreatedAt]


# --- Knowledge base (shared by all users) ---


class KnowledgeChunk(Base):
    __tablename__ = "knowledge_chunks"

    id: Mapped[IdPk]  # same id as the point in Qdrant
    topic: Mapped[str] = mapped_column(String(60), index=True)
    source: Mapped[str] = mapped_column(String(300), unique=True)  # file + heading
    content: Mapped[str] = mapped_column(Text)
    content_hash: Mapped[str] = mapped_column(String(64))
    kb_version: Mapped[int]


class Question(Base):
    __tablename__ = "questions"
    __table_args__ = (
        one_of("difficulty", "easy", "medium", "hard"),
        one_of("importance", "high", "medium", "low"),
        Index(None, "topic", "difficulty"),
    )

    id: Mapped[IdPk]  # same id as the point in Qdrant
    topic: Mapped[str] = mapped_column(String(60))
    difficulty: Mapped[str] = mapped_column(String(10))
    role_tags: Mapped[StringList]
    text: Mapped[str] = mapped_column(Text)
    key_points: Mapped[StringList]
    model_answer: Mapped[str] = mapped_column(Text)
    importance: Mapped[str] = mapped_column(String(10))
    meta: Mapped[JsonObject] = mapped_column(default=dict, server_default="{}")
    content_hash: Mapped[str] = mapped_column(String(64))


class Bookmark(Base):
    __tablename__ = "bookmarks"
    __table_args__ = (one_of("status", "to_revise", "done"),)

    user_id: Mapped[OwnerId] = mapped_column(primary_key=True)
    question_id: Mapped[UUID] = mapped_column(
        ForeignKey("questions.id", ondelete="CASCADE"), primary_key=True, index=True
    )
    status: Mapped[str] = mapped_column(String(10))
    note: Mapped[str | None] = mapped_column(Text)
    created_at: Mapped[CreatedAt]


# --- Quizzes ---


class QuizItem(Base):
    __tablename__ = "quiz_items"
    __table_args__ = (
        one_of("difficulty", "easy", "medium", "hard"),
        one_of("origin", "curated", "generated"),
        one_of("review_status", "pending", "approved", "rejected"),
        between("correct_index", 0, 3),
        CheckConstraint("jsonb_array_length(options) = 4", name="four_options"),
        Index(None, "topic", "difficulty", "review_status"),
    )

    id: Mapped[IdPk]
    topic: Mapped[str] = mapped_column(String(60))
    difficulty: Mapped[str] = mapped_column(String(10))
    stem: Mapped[str] = mapped_column(Text)
    options: Mapped[JsonList]
    correct_index: Mapped[int]
    explanation: Mapped[str] = mapped_column(Text)
    source_ids: Mapped[list[UUID]] = mapped_column(ARRAY(PG_UUID))
    origin: Mapped[str] = mapped_column(String(10))
    review_status: Mapped[str] = mapped_column(String(10), default="pending")
    kb_version: Mapped[int]


class QuizAttempt(Base):
    __tablename__ = "quiz_attempts"
    __table_args__ = (one_of("mode", "practice", "timed"), Index(None, "user_id", "created_at"))

    id: Mapped[IdPk]
    user_id: Mapped[OwnerId]
    topic: Mapped[str] = mapped_column(String(60))
    difficulty: Mapped[str] = mapped_column(String(10))
    mode: Mapped[str] = mapped_column(String(10))
    item_ids: Mapped[list[UUID]] = mapped_column(ARRAY(PG_UUID))
    # One entry per item: the position in `options`, -1 for "no answer", null while it is open.
    answers: Mapped[JsonList]
    score: Mapped[int | None]  # correct answers
    time_taken_s: Mapped[int | None]
    created_at: Mapped[CreatedAt]
    finished_at: Mapped[Timestamp | None]

    @property
    def questions(self) -> int:
        return len(self.item_ids)


# --- Interviews ---


class InterviewSession(Base):
    __tablename__ = "interview_sessions"
    __table_args__ = (
        one_of("type", "technical", "hr", "mixed", "project_deep_dive", "dsa_approach"),
        one_of("difficulty", "easy", "medium", "hard"),
        one_of("status", "active", "finished", "abandoned"),
        between("num_questions", 1, 30),
        between("overall_score", 0, 100),
        Index(None, "user_id", "created_at"),
    )

    id: Mapped[IdPk]
    user_id: Mapped[OwnerId]
    # The session and its report stay when the resume or JD is deleted.
    resume_id: Mapped[UUID | None] = mapped_column(
        ForeignKey("resumes.id", ondelete="SET NULL"), index=True
    )
    jd_id: Mapped[UUID | None] = mapped_column(
        ForeignKey("job_descriptions.id", ondelete="SET NULL"), index=True
    )
    type: Mapped[str] = mapped_column(String(20))
    role: Mapped[str] = mapped_column(String(100))
    difficulty: Mapped[str] = mapped_column(String(10))
    num_questions: Mapped[int]
    status: Mapped[str] = mapped_column(String(10), default="active", server_default="active")
    # Two tables point at each other, so this key is added after both exist.
    current_turn_id: Mapped[UUID | None] = mapped_column(
        ForeignKey("turns.id", ondelete="SET NULL", use_alter=True)
    )
    overall_score: Mapped[float | None]
    report: Mapped[JsonObject | None]
    created_at: Mapped[CreatedAt]
    finished_at: Mapped[Timestamp | None]
    # Set while a request works on the interview, so that a second one is turned away.
    busy_until: Mapped[Timestamp | None]


class Turn(Base):
    __tablename__ = "turns"
    __table_args__ = (
        UniqueConstraint("session_id", "index"),
        one_of("answer_mode", "text", "voice"),
    )

    id: Mapped[IdPk]
    session_id: Mapped[UUID] = mapped_column(
        ForeignKey("interview_sessions.id", ondelete="CASCADE")
    )
    index: Mapped[int]
    topic: Mapped[str] = mapped_column(String(60))
    question: Mapped[str] = mapped_column(Text)
    is_followup: Mapped[bool] = mapped_column(default=False, server_default="false")
    source_ids: Mapped[list[UUID]] = mapped_column(ARRAY(PG_UUID), server_default="{}")
    answer_text: Mapped[str | None] = mapped_column(Text)
    answer_mode: Mapped[str | None] = mapped_column(String(5))
    delivery: Mapped[JsonObject | None]
    used_hint: Mapped[bool] = mapped_column(default=False, server_default="false")
    hint: Mapped[str | None] = mapped_column(Text)
    skipped: Mapped[bool] = mapped_column(default=False, server_default="false")
    scores: Mapped[JsonObject | None]
    feedback: Mapped[str | None] = mapped_column(Text)
    ideal_answer: Mapped[str | None] = mapped_column(Text)
    latency_ms: Mapped[int | None]
    tokens: Mapped[int | None]


class TopicMastery(Base):
    __tablename__ = "topic_mastery"
    __table_args__ = (Index(None, "user_id", "due_at"),)

    user_id: Mapped[OwnerId] = mapped_column(primary_key=True)
    topic: Mapped[str] = mapped_column(String(60), primary_key=True)
    score: Mapped[float]
    attempts: Mapped[int] = mapped_column(default=0, server_default="0")
    ease: Mapped[float] = mapped_column(default=2.5, server_default="2.5")
    interval_days: Mapped[int] = mapped_column(default=0, server_default="0")
    due_at: Mapped[Timestamp]


class PracticeAnswer(Base):
    __tablename__ = "practice_answers"
    __table_args__ = (Index(None, "user_id", "created_at"),)

    id: Mapped[IdPk]
    user_id: Mapped[OwnerId]
    question_id: Mapped[UUID] = mapped_column(
        ForeignKey("questions.id", ondelete="CASCADE"), index=True
    )
    answer_text: Mapped[str] = mapped_column(Text)
    scores: Mapped[JsonObject]
    feedback: Mapped[str] = mapped_column(Text)
    ideal_answer: Mapped[str] = mapped_column(Text)
    source_ids: Mapped[list[UUID]] = mapped_column(ARRAY(PG_UUID))
    created_at: Mapped[CreatedAt]


# --- Operations ---


class UsageLog(Base):
    __tablename__ = "usage_logs"

    id: Mapped[IdPk]
    # Cost totals must stay correct after an account is deleted. The rows hold no user content.
    user_id: Mapped[UUID | None] = mapped_column(
        ForeignKey("users.id", ondelete="SET NULL"), index=True
    )
    feature: Mapped[str] = mapped_column(String(40))
    model: Mapped[str] = mapped_column(String(60))
    prompt_tokens: Mapped[int] = mapped_column(default=0)
    completion_tokens: Mapped[int] = mapped_column(default=0)
    cost_usd: Mapped[float] = mapped_column(default=0)
    latency_ms: Mapped[int] = mapped_column(default=0)
    cache_hit: Mapped[bool] = mapped_column(default=False)
    created_at: Mapped[CreatedAt] = mapped_column(index=True)
