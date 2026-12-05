"""Request and response bodies."""

from datetime import date, datetime
from typing import Annotated, Any, Literal, Self
from uuid import UUID

from pydantic import (
    AfterValidator,
    BaseModel,
    ConfigDict,
    EmailStr,
    Field,
    StringConstraints,
    field_validator,
    model_validator,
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
    is_demo: bool = Field(description="A temporary account with sample data")
    can_use_ai: bool = Field(description="Approved by an admin, or an admin: AI features work")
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


class Bullet(BaseModel):
    original: str = Field(description="The line of the resume it replaces, empty if it is new")
    improved: str
    why: str = Field(description="One short sentence: what is better now for this job")


class ProjectBullets(BaseModel):
    project: str
    bullets: list[Bullet]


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
    bullet_suggestions: list[ProjectBullets] | None = Field(
        description="Empty until /matches/{id}/improve-bullets is called"
    )
    created_at: datetime


# --- Interviews ---

InterviewType = Literal["technical", "hr", "mixed", "project_deep_dive", "dsa_approach"]
Role = Literal["sde", "backend", "frontend", "data_analyst", "ml_engineer"]
Difficulty = Literal["easy", "medium", "hard"]


class PresetOut(ResponseBody):
    key: str
    name: str
    description: str
    type: InterviewType
    role: Role
    num_questions: int


class InterviewCreate(RequestBody):
    """Name a preset, or describe the interview yourself."""

    preset: str | None = Field(None, max_length=60, description="A key from /interviews/presets")
    type: InterviewType | None = None
    role: Role = "sde"
    difficulty: Difficulty = "medium"
    num_questions: int = Field(6, ge=1, le=30)
    resume_id: UUID | None = None
    jd_id: UUID | None = None

    @model_validator(mode="after")
    def _one_way(self) -> Self:
        if (self.preset is None) == (self.type is None):
            raise ValueError("Give either a preset or a type")
        return self


AnswerText = Annotated[str, StringConstraints(strip_whitespace=True, min_length=1, max_length=5000)]


class AnswerRequest(RequestBody):
    """`turn_id` says which question is meant, so a late click cannot answer the next one."""

    turn_id: UUID
    text: AnswerText
    mode: Literal["text", "voice"] = Field("text", description="voice: the text was spoken")


class Delivery(ResponseBody):
    """How something was spoken."""

    duration_s: float = Field(description="From the first to the last sound")
    longest_pause_s: float
    words_per_minute: int | None = Field(description="Empty without a real transcript")
    fillers_per_minute: float | None
    fillers: dict[str, int] = Field(description="How often each was said, most frequent first")
    tips: list[str]


class Transcript(ResponseBody):
    text: str = Field(description="Let the user check it, then send it as the answer")
    delivery: Delivery = Field(description="Of all recordings for this answer")


class TurnRequest(RequestBody):
    turn_id: UUID


class SourceOut(ResponseBody):
    number: int = Field(description="The [1] in the ideal answer")
    source: str
    content: str


class Scores(ResponseBody):
    """Coding problems are rated by other things than questions, so the names differ."""

    overall: float
    ratings: dict[str, float]

    @model_validator(mode="before")
    @classmethod
    def _from_row(cls, value: Any) -> Any:
        """Stored in one level: {"depth": 4, ..., "overall": 6.4}."""
        if isinstance(value, dict) and "ratings" not in value:
            ratings = {name: rating for name, rating in value.items() if name != "overall"}
            return {"overall": value["overall"], "ratings": ratings}
        return value


class TurnRow(ResponseBody):
    """The stored part of a turn. Everything from `scores` on is empty until it is answered."""

    id: UUID
    index: int
    topic: str
    question: str
    is_followup: bool
    hint: str | None
    used_hint: bool
    skipped: bool
    answer_text: str | None
    answer_mode: str | None
    scores: Scores | None
    feedback: str | None
    ideal_answer: str | None


class TurnOut(TurnRow):
    number: int = Field(description="Position in the interview. A follow-up shares it")
    delivery: Delivery | None = Field(description="Only for spoken answers")
    sources: list[SourceOut] = Field(description="Empty until the question is answered")


class InterviewSummary(ResponseBody):
    id: UUID
    type: str
    role: str
    difficulty: str
    num_questions: int
    status: Literal["active", "finished", "abandoned"]
    overall_score: float | None
    created_at: datetime
    finished_at: datetime | None


class InterviewOut(InterviewSummary):
    resume_id: UUID | None
    jd_id: UUID | None
    current_turn_id: UUID | None = Field(description="The open question, if there is one")
    turns: list[TurnOut]


class AnswerResult(ResponseBody):
    turn: TurnOut
    finished: bool = Field(description="If not, open the stream for the next question")


class TopicScore(ResponseBody):
    topic: str
    name: str
    score: int
    questions: int


class Report(ResponseBody):
    overall_score: int | None
    planned_questions: int
    answered_questions: int
    skipped: int
    hints_used: int
    ratings: dict[str, float] = Field(description="Means from 1 to 10 of each rating")
    speaking: Delivery | None = Field(None, description="Of all spoken answers together")
    topics: list[TopicScore]
    strengths: list[str]
    weak_topics: list[str]
    next_steps: list[str]


class ReportOut(ResponseBody):
    interview: InterviewSummary
    report: Report
    turns: list[TurnOut]


# --- Practice ---


class PracticeAnswerRequest(RequestBody):
    text: AnswerText


class PracticeResult(ResponseBody):
    answer_text: str
    scores: Scores
    feedback: str
    ideal_answer: str
    sources: list[SourceOut]


class PracticeQuestion(ResponseBody):
    id: UUID
    topic: str
    difficulty: str
    text: str
    result: PracticeResult | None = Field(description="Empty until it is answered")


# --- Question bank ---

Topic = Literal[
    "dsa",
    "dbms",
    "os",
    "cn",
    "oop",
    "python",
    "javascript_web",
    "ml_basics",
    "system_design",
    "hr",
]
BankTopic = Topic | Literal["dsa_problems"]  # coding problems have no notes or quizzes of their own
BookmarkStatus = Literal["to_revise", "done"]


class BookmarkUpdate(RequestBody):
    status: BookmarkStatus
    note: Annotated[str, StringConstraints(strip_whitespace=True, max_length=2000)] | None = None


class BookmarkOut(ResponseBody):
    status: BookmarkStatus
    note: str | None


class QuestionSummary(ResponseBody):
    id: UUID
    topic: str
    difficulty: str
    importance: str = Field(description="How common it is in interviews, by our own judgement")
    text: str
    bookmark: BookmarkOut | None


class QuestionDetail(QuestionSummary):
    key_points: list[str]
    model_answer: str
    sources: list[SourceOut]


# --- Quizzes ---

QuizMode = Literal["practice", "timed"]


class QuizCreate(RequestBody):
    topic: Topic
    difficulty: Difficulty | Literal["mixed"] = "mixed"
    count: int = Field(5, ge=5, le=30)
    mode: QuizMode = "practice"


class QuizAnswer(RequestBody):
    question_id: UUID
    choice: Annotated[int, Field(ge=0, le=3)] | None = Field(
        description="Position in `options`, or null if the time ran out"
    )


class QuizResult(ResponseBody):
    correct_choice: int
    explanation: str
    sources: list[SourceOut]


class QuizQuestion(ResponseBody):
    id: UUID
    difficulty: str
    text: str
    options: list[str]
    seconds: int | None = Field(description="Time to answer, only in timed mode")
    generated: bool = Field(description="Written by the AI")
    answered: bool
    choice: int | None = Field(description="Empty also if the time ran out")
    result: QuizResult | None = Field(description="Empty until the user may see it")


class QuizBase(ResponseBody):
    id: UUID
    topic: str
    difficulty: str
    mode: str
    score: int | None = Field(description="Correct answers, empty until it is finished")
    time_taken_s: int | None
    created_at: datetime
    finished_at: datetime | None


class QuizOut(QuizBase):
    questions: list[QuizQuestion]


class QuizSummary(QuizBase):
    questions: int = Field(description="How many")


# --- Dashboard ---


class TrendPoint(ResponseBody):
    id: UUID
    type: str
    finished_at: datetime
    overall_score: float


class Mastery(ResponseBody):
    topic: str
    name: str
    score: float = Field(description="Moving average from 0 to 100")
    attempts: int
    due: bool = Field(description="Time to practise it again")


class Dashboard(ResponseBody):
    trend: list[TrendPoint] = Field(description="The last 20 finished interviews, oldest first")
    mastery: list[Mastery] = Field(description="Weakest topic first")
    interviews_this_week: int
    streak_days: int = Field(description="Days in a row with an interview, practice or a quiz")
    practised_today: int = Field(description="Questions answered in practice mode")
    recent: list[InterviewSummary]
    recent_quizzes: list[QuizSummary]
    to_revise: int = Field(description="Questions on the revision list")


# --- Admin ---


class UsageDay(ResponseBody):
    day: date
    calls: int
    cost_usd: float
    cache_hits: int
    cache_lookups: int


class UsageFeature(ResponseBody):
    feature: str
    model: str
    calls: int
    prompt_tokens: int
    completion_tokens: int
    cost_usd: float
    avg_latency_ms: int = Field(description="Without calls that the cache answered")


class Usage(ResponseBody):
    days: list[UsageDay] = Field(description="Every day, also those without calls")
    features: list[UsageFeature]
    users: int
    interviews: int = Field(description="Started in this time")


class ReviewItem(ResponseBody):
    """A quiz question with its answer, for the review."""

    id: UUID
    topic: str
    difficulty: str
    stem: str
    options: list[str]
    correct_index: int
    explanation: str
    origin: str
    review_status: str
    sources: list[SourceOut]


class ReviewUpdate(RequestBody):
    review_status: Literal["approved", "rejected"]


class AccountOut(ResponseBody):
    """An account as the admin sees it when deciding about access."""

    id: UUID
    email: str
    full_name: str
    role: Literal["user", "admin"]
    is_approved: bool
    created_at: datetime


class AccessUpdate(RequestBody):
    is_approved: bool


class IngestResult(ResponseBody):
    version: int
    chunks: int
    questions: int
    quiz_questions: int
    embedded: int
    rebuilt: bool = Field(description="False if nothing had changed")


# --- System ---


class Health(ResponseBody):
    status: Literal["ok"] = "ok"


class Readiness(ResponseBody):
    ready: bool
    checks: dict[str, bool]
