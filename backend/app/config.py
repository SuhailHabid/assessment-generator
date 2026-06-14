"""Application settings loaded from environment variables / .env file."""
from functools import lru_cache

from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    model_config = SettingsConfigDict(env_file=".env", env_file_encoding="utf-8", extra="ignore")

    # If unset, the app falls back to the deterministic mock provider so the
    # whole system is runnable and testable without any API key.
    anthropic_api_key: str | None = None

    # Sonnet is the default for the quality/cost balance; see docs/ARCHITECTURE.md.
    generation_model: str = "claude-sonnet-4-6"

    # Upper limit for questions per assessment (MAX_QUESTIONS env var).
    max_questions: int = 20

    database_url: str = "sqlite:///./assessments.db"
    cors_origins: str = "http://localhost:5173,http://127.0.0.1:5173"

    @property
    def cors_origin_list(self) -> list[str]:
        return [o.strip() for o in self.cors_origins.split(",") if o.strip()]


@lru_cache
def get_settings() -> Settings:
    return Settings()
