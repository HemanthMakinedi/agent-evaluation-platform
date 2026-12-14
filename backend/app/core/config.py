"""Centralized environment-driven configuration for the Agent Evaluation Platform."""

from functools import lru_cache
from pathlib import Path
from typing import List, Literal

from pydantic import Field, field_validator
from pydantic_settings import BaseSettings, SettingsConfigDict

BASE_DIR = Path(__file__).resolve().parents[3]


class Settings(BaseSettings):
    """Application settings loaded from environment variables and `.env`."""

    model_config = SettingsConfigDict(
        env_file=(str(BASE_DIR / ".env"), ".env"),
        env_file_encoding="utf-8",
        case_sensitive=False,
        extra="ignore",
    )

    # Application
    app_name: str = "Agent Evaluation Platform"
    app_version: str = "0.1.0"
    app_env: str = "development"
    app_debug: bool = False
    log_level: str = "INFO"
    api_host: str = "0.0.0.0"
    api_port: int = 8000
    api_auth_enabled: bool = False
    api_auth_api_key: str = ""
    cors_origins: List[str] = Field(
        default_factory=lambda: ["http://localhost:5173", "http://127.0.0.1:5173"]
    )

    # Database
    database_url: str = "sqlite+aiosqlite:///./agent_eval.db"
    db_echo: bool = False

    # Evaluation Engine Defaults
    evaluator_mode: Literal["mock", "live"] = "mock"
    eval_pass_threshold: float = 0.75
    eval_partial_threshold: float = 0.45
    eval_timeout_seconds: float = 30.0
    eval_max_retries: int = 2
    eval_retry_backoff_base_seconds: float = 0.25

    # Evaluator Feature Flags
    rule_based_evaluator_enabled: bool = True
    deepeval_evaluator_enabled: bool = True
    ragas_evaluator_enabled: bool = True

    # Optional Live LLM Judge Credentials
    eval_llm_base_url: str = "https://api.openai.com/v1"
    eval_llm_api_key: str = ""
    eval_llm_model: str = "gpt-4o-mini"

    @field_validator("cors_origins", mode="before")
    @classmethod
    def parse_cors_origins(cls, value: object) -> List[str]:
        """Support comma-separated strings or lists for CORS_ORIGINS."""
        if isinstance(value, str):
            return [origin.strip() for origin in value.split(",") if origin.strip()]
        if isinstance(value, list):
            return [str(origin).strip() for origin in value if str(origin).strip()]
        return ["http://localhost:5173"]

    @property
    def sync_database_url(self) -> str:
        """Return a synchronous SQLAlchemy URL for Alembic migrations."""
        if self.database_url.startswith("sqlite+aiosqlite://"):
            return self.database_url.replace("sqlite+aiosqlite://", "sqlite://", 1)
        return self.database_url


@lru_cache(maxsize=1)
def get_settings() -> Settings:
    """Return cached application settings instance."""
    return Settings()
