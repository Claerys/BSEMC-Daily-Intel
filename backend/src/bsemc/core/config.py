"""One Settings object, read from the environment (prefix BSEMC_) and an optional .env file.

Only infrastructure settings live here. Things analysts tune (scoring profiles, schedules,
source registry) live in Postgres, versioned, so they change without a redeploy.
"""

from functools import lru_cache
from pathlib import Path
from typing import Literal

from pydantic import Field
from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    model_config = SettingsConfigDict(env_prefix="BSEMC_", env_file=".env", extra="ignore")

    env: Literal["dev", "test", "prod"] = "dev"
    database_url: str = "postgresql+psycopg://bsemc:bsemc@localhost:5434/bsemc"
    redis_url: str = "redis://localhost:6380/0"
    searxng_url: str = "http://localhost:8889"
    blob_dir: Path = Path("./var/blobs")
    log_level: str = "INFO"
    log_json: bool = False
    user_agent: str = "bsemc-research/0.1 (internal research club)"
    # A job claimed but not finished within this lease is considered abandoned and may be re-run.
    job_lease_seconds: int = Field(default=900, ge=30)

    # LLM routing (docs/08-llm-strategy.md). Keys come from the environment only.
    llm_provider: Literal["openai_compatible", "anthropic", "none"] = "openai_compatible"
    llm_base_url: str = "http://localhost:11434/v1"  # Ollama
    llm_model: str = "qwen3:8b"  # `make ollama-model` builds bsemc-qwen3-8b (8K context) and is recommended
    llm_no_thinking: bool = True
    llm_price_in: float = 0.0  # USD per million tokens (0 for local models)
    llm_price_out: float = 0.0
    openai_api_key: str | None = None
    anthropic_api_key: str | None = None
    embed_provider: Literal["ollama", "hash"] = "ollama"
    embed_model: str = "bge-m3"

    # Delivery: Resend if an API key is set, else SMTP, else the outbox directory (.eml files).
    resend_api_key: str | None = None
    mail_reply_to: str | None = None
    mail_logo_url: str | None = None  # a hosted copy of the club logo for the email masthead (optional)
    smtp_host: str | None = None
    smtp_port: int = 587
    smtp_user: str | None = None
    smtp_password: str | None = None
    mail_from: str = "BSEMC Flagship ONE <research@localhost>"
    outbox_dir: Path = Path("./var/outbox")
    require_approval: bool = True  # a human approves each briefing before it is sent (club rule)
    data_dir: Path | None = None
    # The club's home time zone (Bocconi, Milan): edition dates, briefing titles, month boundaries,
    # and the default for new recipients. Each recipient still gets briefings at their own local time.
    club_timezone: str = "Europe/Rome"
    # Admin sign-in (`bsemc admin-user <name>` writes these). Unset: the admin API refuses every request.
    admin_username: str | None = None
    admin_password_hash: str | None = None  # scrypt, never the password itself
    session_secret: str | None = None  # random; rotating it signs everyone out
    session_days: int = Field(default=7, ge=1, le=90)
    cookie_secure: bool = False  # true when the admin is served over HTTPS  # data/registry, data/private, data/eval; default: the repository's data/


@lru_cache
def get_settings() -> Settings:
    return Settings()
