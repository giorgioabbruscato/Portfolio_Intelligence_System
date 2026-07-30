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
    # Comma-separated browser origins allowed by CORS (Vite dev defaults).
    cors_origins: str = "http://127.0.0.1:5173,http://localhost:5173"
    # When true and ``frontend_dist_dir`` contains index.html, mount SPA at /app.
    serve_frontend: bool = True
    frontend_dist_dir: str = "frontend/dist"


def get_settings() -> Settings:
    """Build Settings from the current environment."""
    return Settings()
