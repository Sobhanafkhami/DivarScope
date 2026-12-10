"""Application settings loaded cleanly from environment variables."""

from __future__ import annotations

from functools import lru_cache
from pathlib import Path
from typing import List

from pydantic import Field, field_validator
from pydantic_settings import BaseSettings, SettingsConfigDict

PROJECT_ROOT = Path(__file__).resolve().parents[3]


class Settings(BaseSettings):
    """Central environment-driven configuration for API, DB, crawler guardrails, and scheduler."""

    model_config = SettingsConfigDict(
        env_file=str(PROJECT_ROOT / ".env"),
        env_file_encoding="utf-8",
        extra="ignore",
        case_sensitive=False,
    )

    APP_NAME: str = "DivarScope Universal Classifieds Crawler"
    APP_VERSION: str = "1.0.0"
    APP_ENV: str = "development"
    LOG_LEVEL: str = "INFO"
    LOG_JSON: bool = False

    # PostgreSQL / Database
    POSTGRES_HOST: str = "localhost"
    POSTGRES_PORT: int = 5434
    POSTGRES_DB: str = "divarscope_universal"
    POSTGRES_USER: str = "divarscope"
    POSTGRES_PASSWORD: str = "divarscope_dev_pg16"

    DATABASE_URL: str = (
        "postgresql+asyncpg://divarscope:divarscope_dev_pg16@localhost:5434/divarscope_universal"
    )
    DATABASE_URL_SYNC: str = (
        "postgresql+psycopg://divarscope:divarscope_dev_pg16@localhost:5434/divarscope_universal"
    )

    # FastAPI Server & Security
    API_HOST: str = "127.0.0.1"
    API_PORT: int = 8000
    API_KEY: str = ""
    CORS_ORIGINS: List[str] = Field(
        default_factory=lambda: ["http://127.0.0.1:8000", "http://localhost:8000"]
    )

    # Exports
    EXPORT_DIR: str = str(PROJECT_ROOT / "exports")

    # Crawler Compliance & Rate Limiting (Conservative Defaults)
    CRAWLER_USER_AGENT: str = (
        "DivarScope-UniversalCollector/1.0 "
        "(+https://github.com/Sobhanafkhami/DivarScope; polite-public-research)"
    )
    CRAWLER_MIN_DELAY_SEC: float = 2.5
    CRAWLER_DEFAULT_DELAY_SEC: float = 3.5
    CRAWLER_MAX_CONCURRENCY: int = 2
    CRAWLER_DEFAULT_CONCURRENCY: int = 1
    CRAWLER_MAX_PAGES_DEFAULT: int = 5
    CRAWLER_MAX_PAGES_HARD_LIMIT: int = 25
    CRAWLER_DEFAULT_LIMIT_PER_KEYWORD: int = 50
    CRAWLER_MAX_LIMIT_PER_KEYWORD: int = 500
    CRAWLER_REQUEST_TIMEOUT_SEC: float = 20.0
    CRAWLER_MAX_RETRIES: int = 2
    CRAWLER_RESPECT_ROBOTS: bool = True
    CRAWLER_DEFAULT_CITIES: List[str] = Field(default_factory=lambda: ["tehran"])

    # Recurring Keyword Scheduler
    SCHEDULER_ENABLED_ON_STARTUP: bool = True
    SCHEDULER_TICK_INTERVAL_SEC: float = 30.0
    SCHEDULER_MIN_INTERVAL_MINUTES: int = 10

    # Authenticated Divar Account & Rate-Limited Contact Lookup Guardrails
    DIVAR_CONTACT_MIN_DELAY_SEC: float = 4.0
    DIVAR_CONTACT_DEFAULT_DELAY_SEC: float = 5.0
    DIVAR_CONTACT_MAX_PER_JOB: int = 200
    DIVAR_CONTACT_DEFAULT_PER_JOB: int = 10
    DIVAR_CONTACT_DAILY_QUOTA_DEFAULT: int = 200
    DIVAR_CONTACT_DAILY_QUOTA_MAX: int = 200

    @field_validator("CRAWLER_MIN_DELAY_SEC")
    @classmethod
    def enforce_hard_min_delay(cls, v: float) -> float:
        """Never allow configuring a minimum delay below 2.0 seconds."""
        return max(2.0, float(v))

    @field_validator("CRAWLER_DEFAULT_DELAY_SEC")
    @classmethod
    def enforce_default_delay(cls, v: float) -> float:
        """Ensure default delay stays conservative."""
        return max(2.0, float(v))

    @field_validator("CRAWLER_MAX_CONCURRENCY")
    @classmethod
    def enforce_max_concurrency(cls, v: int) -> int:
        """Bound maximum per-source concurrency to prevent aggressive scraping."""
        return max(1, min(4, int(v)))

    @field_validator("CRAWLER_DEFAULT_CONCURRENCY")
    @classmethod
    def enforce_default_concurrency(cls, v: int) -> int:
        return max(1, min(4, int(v)))

    @field_validator("SCHEDULER_TICK_INTERVAL_SEC")
    @classmethod
    def enforce_min_tick_interval(cls, v: float) -> float:
        return max(5.0, float(v))

    @field_validator("SCHEDULER_MIN_INTERVAL_MINUTES")
    @classmethod
    def enforce_min_schedule_interval(cls, v: int) -> int:
        return max(5, int(v))

    @field_validator("DIVAR_CONTACT_MIN_DELAY_SEC")
    @classmethod
    def enforce_contact_min_delay(cls, v: float) -> float:
        return max(4.0, float(v))

    @field_validator("DIVAR_CONTACT_MAX_PER_JOB")
    @classmethod
    def enforce_contact_max_per_job(cls, v: int) -> int:
        return max(1, min(200, int(v)))

    @field_validator("DIVAR_CONTACT_DAILY_QUOTA_DEFAULT")
    @classmethod
    def enforce_contact_daily_quota_default(cls, v: int) -> int:
        return max(1, min(200, int(v)))

    @field_validator("DIVAR_CONTACT_DAILY_QUOTA_MAX")
    @classmethod
    def enforce_contact_daily_quota_max(cls, v: int) -> int:
        return max(1, min(200, int(v)))


@lru_cache(maxsize=1)
def get_settings() -> Settings:
    """Return cached Settings instance."""
    return Settings()
