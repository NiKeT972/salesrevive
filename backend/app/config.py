"""Application settings, read from the repo-root `.env` (see `.env.example`).

Secrets are never logged: `Settings.public()` returns a redacted view for the API and logs.
"""
from __future__ import annotations

from functools import lru_cache
from pathlib import Path

from pydantic_settings import BaseSettings, SettingsConfigDict
from sqlalchemy.engine import make_url

BACKEND_DIR = Path(__file__).resolve().parents[1]
REPO_ROOT = BACKEND_DIR.parent
VAR_DIR = BACKEND_DIR / "var"  # local, git-ignored: SQLite DB, checkpoints, reports


class Settings(BaseSettings):
    model_config = SettingsConfigDict(env_file=REPO_ROOT / ".env", env_file_encoding="utf-8", extra="ignore")

    # app
    app_mode: str = "demo"
    port: int = 8000
    log_level: str = "INFO"
    data_seed: int = 42
    cors_origins: str = "http://localhost:5173,http://localhost:8000"

    # database
    database_url: str = ""
    postgres_url: str = ""
    vercel: bool = False

    # LLM
    groq_api_key: str = ""
    groq_model_main: str = "openai/gpt-oss-120b"
    groq_model_fast: str = "llama-3.1-8b-instant"
    llm_timeout_s: float = 30.0

    # tracing
    langsmith_api_key: str = ""
    langsmith_project: str = "salesrevive"
    langsmith_tracing: bool = False

    # agent behaviour
    followup_days: int = 7
    escalate_after_days: int = 15
    simulation_days: int = 60
    escalation_config: str = "config/escalation.yaml"

    # email
    email_enabled: bool = False
    smtp_host: str = "smtp.gmail.com"
    smtp_port: int = 587
    smtp_user: str = ""
    smtp_password: str = ""
    smtp_from_name: str = "Aqualine Dealer Desk"
    email_redirect_to: str = ""

    # WhatsApp
    whatsapp_enabled: bool = False
    whatsapp_token: str = ""
    whatsapp_phone_number_id: str = ""
    whatsapp_api_version: str = "v21.0"
    whatsapp_redirect_to: str = ""

    @property
    def db_url(self) -> str:
        """SQLAlchemy URL: DATABASE_URL if set, else a local SQLite file."""
        configured = self.database_url or self.postgres_url
        if configured:
            parsed = make_url(configured)
            if parsed.drivername in {"postgres", "postgresql"}:
                return parsed.set(drivername="postgresql+psycopg").render_as_string(hide_password=False)
            if not self.vercel or parsed.drivername == "postgresql+psycopg":
                return configured
        if self.vercel:
            raise RuntimeError("Set DATABASE_URL to a persistent Postgres database for Vercel.")
        VAR_DIR.mkdir(parents=True, exist_ok=True)
        return f"sqlite:///{(VAR_DIR / 'salesrevive.db').as_posix()}"

    @property
    def llm_enabled(self) -> bool:
        return bool(self.groq_api_key.strip())

    @property
    def cors_list(self) -> list[str]:
        return [o.strip() for o in self.cors_origins.split(",") if o.strip()]

    def public(self) -> dict:
        """What the UI may see: modes and flags, never keys or passwords."""
        return {
            "app_mode": self.app_mode,
            "llm": {"enabled": self.llm_enabled, "main_model": self.groq_model_main,
                    "fast_model": self.groq_model_fast},
            "database": "postgres" if (self.database_url or self.postgres_url).startswith("postgres") else "sqlite",
            "email_real": self.email_enabled and self.app_mode == "live",
            "whatsapp_real": self.whatsapp_enabled and self.app_mode == "live",
            "tracing": bool(self.langsmith_api_key) and self.langsmith_tracing,
        }


@lru_cache
def get_settings() -> Settings:
    return Settings()
