"""All settings come from environment variables (or a local .env file)."""

from functools import lru_cache
from typing import Annotated, Literal, Self

from pydantic import SecretStr, field_validator, model_validator
from pydantic_settings import BaseSettings, NoDecode, SettingsConfigDict

DEFAULT_JWT_SECRET = "change-me-local-development-only"  # noqa: S105  (refused in production)


class Settings(BaseSettings):
    model_config = SettingsConfigDict(env_file=("../.env", ".env"), extra="ignore")

    app_env: Literal["development", "test", "production"] = "development"
    public_app_url: str = "http://127.0.0.1:5173"
    cors_origins: Annotated[list[str], NoDecode] = ["http://127.0.0.1:5173"]
    max_request_bytes: int = 12 * 1024 * 1024

    database_url: str = "postgresql+psycopg://preppilot:preppilot@127.0.0.1:5432/preppilot"
    qdrant_url: str = "http://127.0.0.1:6333"
    qdrant_api_key: SecretStr = SecretStr("")
    qdrant_prefix: str = ""
    redis_url: str = ""

    jwt_secret: SecretStr = SecretStr(DEFAULT_JWT_SECRET)
    access_token_minutes: int = 15
    refresh_token_days: int = 7

    llm_provider: Literal["openai", "fake"] = "fake"
    openai_api_key: SecretStr = SecretStr("")
    openai_chat_model: str = "gpt-6-luna"
    openai_eval_model: str = "gpt-6.1-terra"
    openai_embed_model: str = "text-embedding-3-small"
    openai_stt_model: str = "gpt-transcribe"
    llm_timeout_seconds: float = 30
    llm_max_retries: int = 3
    price_per_1k_input_chat: float = 0.0001
    price_per_1k_output_chat: float = 0.0005
    price_per_1k_input_eval: float = 0.001
    price_per_1k_output_eval: float = 0.005
    price_per_1k_input_embed: float = 0.00002
    price_per_minute_stt: float = 0.0045

    max_resume_mb: int = 5
    max_audio_seconds: int = 120
    max_sessions_per_day: int = 5
    new_users_need_approval: bool = True  # an admin approves each account before it uses the AI
    max_quiz_generations_per_day: int = 20
    reranker: Literal["local", "none"] = "none"  # it lowered recall (decisions, 56)
    rerank_model: str = "Xenova/ms-marco-MiniLM-L-6-v2"

    client_ip_header: str = ""  # set only if the proxy in front always overwrites it
    rate_limit_login_ip: str = "10/minute"
    rate_limit_login_email: str = "5/minute"
    rate_limit_register: str = "5/hour"
    rate_limit_analysis: str = "20/hour"
    rate_limit_answer: str = "30/minute"
    rate_limit_audio_upload: str = "10/minute"
    rate_limit_practice: str = "30/day"
    rate_limit_quiz: str = "20/hour"
    rate_limit_search: str = "30/minute"
    rate_limit_demo: str = "5/hour"
    rate_limit_forgot_password: str = "3/hour"  # noqa: S105  (a limit, not a password)

    smtp_host: str = "127.0.0.1"
    smtp_port: int = 1025
    smtp_user: str = ""
    smtp_password: SecretStr = SecretStr("")
    smtp_from: str = "PrepPilot <no-reply@preppilot.local>"

    @field_validator("cors_origins", mode="before")
    @classmethod
    def _split_origins(cls, value: object) -> object:
        if isinstance(value, str):
            return [origin.strip().rstrip("/") for origin in value.split(",") if origin.strip()]
        return value

    @field_validator("database_url")
    @classmethod
    def _use_psycopg(cls, value: str) -> str:
        """Hosts hand out postgresql:// or postgres:// URLs; SQLAlchemy needs the driver name."""
        scheme, _, rest = value.partition("://")
        return f"postgresql+psycopg://{rest}" if scheme in {"postgres", "postgresql"} else value

    @model_validator(mode="after")
    def _check_production(self) -> Self:
        secret = self.jwt_secret.get_secret_value()
        if self.app_env == "production" and (secret == DEFAULT_JWT_SECRET or len(secret) < 32):
            raise ValueError("JWT_SECRET must be a random value of 32+ characters in production")
        if self.llm_provider == "openai" and not self.openai_api_key.get_secret_value():
            raise ValueError("LLM_PROVIDER=openai needs OPENAI_API_KEY")
        return self


@lru_cache
def get_settings() -> Settings:
    return Settings()
