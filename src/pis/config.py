"""Application settings loaded from environment / `.env`."""

from pydantic_settings import BaseSettings, SettingsConfigDict

# Profiles that enable fail-closed auth when ``PIS_API_KEY`` is empty
# (unless ``PIS_ALLOW_OPEN_API`` is explicitly true).
_PRODUCTION_ENV_NAMES = frozenset({"production", "prod"})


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
    # Runtime profile (§32.1): ``development`` (default) allows empty ``PIS_API_KEY``
    # for laptop/tests. ``production`` / ``prod`` refuse start (and reject gated
    # routes) when the key is empty unless ``PIS_ALLOW_OPEN_API`` is true.
    pis_env: str = "development"
    # Explicit open-API escape hatch for production only. Default false — never
    # leave this true on a shared host. Local/dev does not need this flag.
    pis_allow_open_api: bool = False
    # OpenAPI UI (§32.2). ``None`` (unset) = auto: serve ``/docs``, ``/redoc``,
    # ``/openapi.json`` in development; disable them in ``production`` / ``prod``
    # (HTTP 404). ``True`` force-enables even in production (not for shared
    # hosts). ``False`` disables in any profile.
    pis_expose_openapi: bool | None = None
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
    # Email notifier (§32.2): STARTTLS is required. Default false = fail closed
    # (no cleartext send) if STARTTLS fails. Set true only for an explicit
    # insecure override — never on shared / production SMTP.
    alert_smtp_allow_insecure: bool = False
    # Broker sync (§29): credentials for a future live BrokerPositionReader only.
    # Default ``fake`` = empty in-memory reader (tests / local). Unknown names
    # fail closed on broker sync endpoints (HTTP 400), never a silent empty fake.
    # Never place orders. Put real keys only in local gitignored ``.env`` —
    # never in source or ``.env.example``.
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


def is_production_env(settings: Settings) -> bool:
    """True when ``PIS_ENV`` is a production profile (``production`` / ``prod``)."""
    return (settings.pis_env or "").strip().lower() in _PRODUCTION_ENV_NAMES


def open_api_allowed(settings: Settings) -> bool:
    """Whether an empty ``PIS_API_KEY`` is permitted (open local / explicit flag).

    - Non-empty key → auth gate on (not open API).
    - Empty key + production + ``pis_allow_open_api`` false → fail closed.
    - Empty key + development (default) → open API (tests / laptop).
    - Empty key + ``pis_allow_open_api`` true → open even in production.
    """
    if (settings.pis_api_key or "").strip():
        return False
    if settings.pis_allow_open_api:
        return True
    return not is_production_env(settings)


def openapi_docs_enabled(settings: Settings) -> bool:
    """Whether FastAPI should mount ``/docs``, ``/redoc``, and ``/openapi.json``.

    - Explicit ``pis_expose_openapi`` True/False wins in every profile.
    - Unset (``None``): enabled outside production; disabled in production/prod.
    """
    if settings.pis_expose_openapi is not None:
        return settings.pis_expose_openapi
    return not is_production_env(settings)


def validate_auth_settings(settings: Settings) -> None:
    """Refuse unsafe production auth: empty key without explicit open-API flag.

    Raises:
        RuntimeError: ``PIS_ENV`` is production, ``PIS_API_KEY`` empty, and
            ``PIS_ALLOW_OPEN_API`` is not true.
    """
    if (settings.pis_api_key or "").strip():
        return
    if open_api_allowed(settings):
        return
    raise RuntimeError(
        "Refusing to start: PIS_ENV=production requires a non-empty PIS_API_KEY "
        "(set PIS_API_KEY, or set PIS_ALLOW_OPEN_API=true for an explicit open "
        "API — not recommended on shared hosts)."
    )
