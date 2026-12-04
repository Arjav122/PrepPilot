import pytest
from pydantic import ValidationError

from app.config import DEFAULT_JWT_SECRET, Settings


def settings(**values: object) -> Settings:
    return Settings(_env_file=None, **values)  # type: ignore[arg-type, call-arg]


@pytest.mark.parametrize("secret", [DEFAULT_JWT_SECRET, "too-short"])
def test_production_refuses_a_weak_jwt_secret(secret: str) -> None:
    with pytest.raises(ValidationError, match="JWT_SECRET"):
        settings(app_env="production", jwt_secret=secret)


def test_production_accepts_a_long_secret() -> None:
    assert settings(app_env="production", jwt_secret="x" * 32).app_env == "production"


def test_openai_needs_a_key() -> None:
    with pytest.raises(ValidationError, match="OPENAI_API_KEY"):
        settings(llm_provider="openai", openai_api_key="")


def test_host_style_database_urls_get_the_driver() -> None:
    url = settings(database_url="postgres://u:p@db.example.com:5432/app?sslmode=require")
    assert url.database_url == "postgresql+psycopg://u:p@db.example.com:5432/app?sslmode=require"


def test_origins_are_split_and_cleaned() -> None:
    value = settings(cors_origins="https://a.example.com/, https://b.example.com")
    assert value.cors_origins == ["https://a.example.com", "https://b.example.com"]


def test_secrets_are_hidden_when_printed() -> None:
    assert "hunter2" not in repr(settings(jwt_secret="hunter2", smtp_password="hunter2"))
