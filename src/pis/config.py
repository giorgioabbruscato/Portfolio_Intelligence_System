"""Application settings loaded from environment / `.env`."""

from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    """Runtime configuration for Portfolio Intelligence System."""

    model_config = SettingsConfigDict(
        env_file=".env",
        env_file_encoding="utf-8",
        extra="ignore",
    )

    database_url: str
    openai_api_key: str | None = None
    embedding_provider: str = "fake"
    # Advisor LLM: ``stub`` = static JSON (safe default, no API key); ``openai`` needs key.
    llm_provider: str = "stub"
    llm_model: str = "gpt-4o-mini"
    # App API auth: when set, write/advise routes require matching ``X-API-Key`` header.
    # Empty/unset = auth disabled (local/dev/tests). Never commit a real value.
    pis_api_key: str | None = None
    # Multi-user (§28): when false (default), single-tenant — only the global
    # ``PIS_API_KEY`` satisfies the gate; no per-user lookup / ownership scoping.
    # When true, per-user keys and portfolio ownership isolation are enabled.
    pis_multi_user: bool = False
    # Comma-separated browser origins allowed by CORS (Vite dev defaults).
    cors_origins: str = "http://127.0.0.1:5173,http://localhost:5173"
    # When true and ``frontend_dist_dir`` contains index.html, mount SPA at /app.
    serve_frontend: bool = True
    frontend_dist_dir: str = "frontend/dist"
    # Alert notifier (§25): stub = persist events only; log | webhook | email optional.
    alert_notifier: str = "stub"
    alert_webhook_url: str | None = None
    alert_email_to: str | None = None
    alert_email_from: str | None = None
    alert_smtp_host: str | None = None
    alert_smtp_port: int = 587
    alert_smtp_user: str | None = None
    alert_smtp_password: str | None = None
    # Broker sync (§29): credentials for a future live BrokerPositionReader only.
    # Default ``fake`` = empty in-memory reader (tests / local). Never place orders.
    # Put real keys only in local gitignored ``.env`` — never in source or ``.env.example``.
    broker_provider: str = "fake"
    broker_api_key: str | None = None
    broker_api_secret: str | None = None
    broker_base_url: str | None = None
    broker_account_id: str | None = None
    # Rate limiting (§30): sliding window on write/advise methods (POST/PUT/PATCH/DELETE).
    # ``0`` = disabled (safe local/test default). ``GET /health`` is never limited.
    rate_limit_requests: int = 0
    rate_limit_window_seconds: int = 60


def get_settings() -> Settings:
    """Build Settings from the current environment."""
    return Settings()
