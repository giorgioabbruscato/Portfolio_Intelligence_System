"""Unit tests for application settings."""

import pytest

from pis.config import Settings, openapi_docs_enabled


def test_settings_reads_database_url_from_env(monkeypatch: pytest.MonkeyPatch) -> None:
    expected = "postgresql+psycopg2://user:pass@localhost:5432/testdb"
    monkeypatch.setenv("DATABASE_URL", expected)
    monkeypatch.delenv("OPENAI_API_KEY", raising=False)

    settings = Settings(_env_file=None)

    assert settings.database_url == expected


def test_settings_llm_defaults_are_safe_without_key(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setenv("DATABASE_URL", "postgresql+psycopg2://u:p@localhost/db")
    monkeypatch.delenv("OPENAI_API_KEY", raising=False)
    monkeypatch.delenv("LLM_PROVIDER", raising=False)
    monkeypatch.delenv("LLM_MODEL", raising=False)

    settings = Settings(_env_file=None)

    assert settings.openai_api_key is None
    assert settings.llm_provider == "stub"
    assert settings.llm_model == "gpt-4o-mini"
    assert settings.embedding_provider == "fake"


def test_settings_reads_llm_provider_and_model_from_env(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    monkeypatch.setenv("DATABASE_URL", "postgresql+psycopg2://u:p@localhost/db")
    monkeypatch.setenv("LLM_PROVIDER", "openai")
    monkeypatch.setenv("LLM_MODEL", "gpt-4o")
    monkeypatch.setenv("OPENAI_API_KEY", "sk-test")

    settings = Settings(_env_file=None)

    assert settings.llm_provider == "openai"
    assert settings.llm_model == "gpt-4o"
    assert settings.openai_api_key == "sk-test"


def test_settings_pis_api_key_from_env(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setenv("DATABASE_URL", "postgresql+psycopg2://u:p@localhost/db")
    monkeypatch.setenv("PIS_API_KEY", "local-dev-key")
    monkeypatch.delenv("OPENAI_API_KEY", raising=False)

    settings = Settings(_env_file=None)

    assert settings.pis_api_key == "local-dev-key"


def test_settings_pis_api_key_default_none(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setenv("DATABASE_URL", "postgresql+psycopg2://u:p@localhost/db")
    monkeypatch.delenv("PIS_API_KEY", raising=False)
    monkeypatch.delenv("OPENAI_API_KEY", raising=False)

    settings = Settings(_env_file=None)

    assert settings.pis_api_key is None


def test_settings_pis_env_defaults_development(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setenv("DATABASE_URL", "postgresql+psycopg2://u:p@localhost/db")
    monkeypatch.delenv("PIS_ENV", raising=False)
    monkeypatch.delenv("PIS_ALLOW_OPEN_API", raising=False)

    settings = Settings(_env_file=None)

    assert settings.pis_env == "development"
    assert settings.pis_allow_open_api is False


def test_settings_pis_env_and_allow_open_api_from_env(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    monkeypatch.setenv("DATABASE_URL", "postgresql+psycopg2://u:p@localhost/db")
    monkeypatch.setenv("PIS_ENV", "production")
    monkeypatch.setenv("PIS_ALLOW_OPEN_API", "true")

    settings = Settings(_env_file=None)

    assert settings.pis_env == "production"
    assert settings.pis_allow_open_api is True


def test_settings_pis_expose_openapi_default_none_auto(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """§32.2: unset knob → auto (dev on, production off)."""
    monkeypatch.setenv("DATABASE_URL", "postgresql+psycopg2://u:p@localhost/db")
    monkeypatch.delenv("PIS_EXPOSE_OPENAPI", raising=False)
    monkeypatch.delenv("PIS_ENV", raising=False)

    settings = Settings(_env_file=None)

    assert settings.pis_expose_openapi is None
    assert openapi_docs_enabled(settings) is True


def test_settings_pis_expose_openapi_from_env(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    monkeypatch.setenv("DATABASE_URL", "postgresql+psycopg2://u:p@localhost/db")
    monkeypatch.setenv("PIS_ENV", "production")
    monkeypatch.setenv("PIS_EXPOSE_OPENAPI", "true")

    settings = Settings(_env_file=None)

    assert settings.pis_expose_openapi is True
    assert openapi_docs_enabled(settings) is True


def test_settings_pis_multi_user_default_false(monkeypatch: pytest.MonkeyPatch) -> None:
    """§28 retrocompat: single-tenant is the safe default."""
    monkeypatch.setenv("DATABASE_URL", "postgresql+psycopg2://u:p@localhost/db")
    monkeypatch.delenv("PIS_MULTI_USER", raising=False)

    settings = Settings(_env_file=None)

    assert settings.pis_multi_user is False


def test_settings_pis_multi_user_from_env(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setenv("DATABASE_URL", "postgresql+psycopg2://u:p@localhost/db")
    monkeypatch.setenv("PIS_MULTI_USER", "true")

    settings = Settings(_env_file=None)

    assert settings.pis_multi_user is True


def test_settings_broker_defaults_are_fake_without_secrets(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """§29: broker knobs default to fake / empty (no secrets in repo defaults)."""
    monkeypatch.setenv("DATABASE_URL", "postgresql+psycopg2://u:p@localhost/db")
    monkeypatch.delenv("BROKER_PROVIDER", raising=False)
    monkeypatch.delenv("BROKER_API_KEY", raising=False)
    monkeypatch.delenv("BROKER_API_SECRET", raising=False)
    monkeypatch.delenv("BROKER_BASE_URL", raising=False)
    monkeypatch.delenv("BROKER_ACCOUNT_ID", raising=False)

    settings = Settings(_env_file=None)

    assert settings.broker_provider == "fake"
    assert settings.broker_api_key is None
    assert settings.broker_api_secret is None
    assert settings.broker_base_url is None
    assert settings.broker_account_id is None


def test_settings_reads_broker_credentials_from_env(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    monkeypatch.setenv("DATABASE_URL", "postgresql+psycopg2://u:p@localhost/db")
    monkeypatch.setenv("BROKER_PROVIDER", "fake")
    monkeypatch.setenv("BROKER_API_KEY", "broker-key-placeholder")
    monkeypatch.setenv("BROKER_API_SECRET", "broker-secret-placeholder")
    monkeypatch.setenv("BROKER_BASE_URL", "https://broker.example.test")
    monkeypatch.setenv("BROKER_ACCOUNT_ID", "acct-1")

    settings = Settings(_env_file=None)

    assert settings.broker_provider == "fake"
    assert settings.broker_api_key == "broker-key-placeholder"
    assert settings.broker_api_secret == "broker-secret-placeholder"
    assert settings.broker_base_url == "https://broker.example.test"
    assert settings.broker_account_id == "acct-1"


def test_settings_alert_smtp_allow_insecure_default_false(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """§32.2: STARTTLS fail-closed unless explicit insecure flag."""
    monkeypatch.setenv("DATABASE_URL", "postgresql+psycopg2://u:p@localhost/db")
    monkeypatch.delenv("ALERT_SMTP_ALLOW_INSECURE", raising=False)

    settings = Settings(_env_file=None)

    assert settings.alert_smtp_allow_insecure is False


def test_settings_alert_smtp_allow_insecure_from_env(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    monkeypatch.setenv("DATABASE_URL", "postgresql+psycopg2://u:p@localhost/db")
    monkeypatch.setenv("ALERT_SMTP_ALLOW_INSECURE", "true")

    settings = Settings(_env_file=None)

    assert settings.alert_smtp_allow_insecure is True


def test_settings_rate_limit_defaults_disabled(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """§30: rate limit off by default (local/test safe)."""
    monkeypatch.setenv("DATABASE_URL", "postgresql+psycopg2://u:p@localhost/db")
    monkeypatch.delenv("RATE_LIMIT_REQUESTS", raising=False)
    monkeypatch.delenv("RATE_LIMIT_WINDOW_SECONDS", raising=False)

    settings = Settings(_env_file=None)

    assert settings.rate_limit_requests == 0
    assert settings.rate_limit_window_seconds == 60


def test_settings_reads_rate_limit_from_env(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setenv("DATABASE_URL", "postgresql+psycopg2://u:p@localhost/db")
    monkeypatch.setenv("RATE_LIMIT_REQUESTS", "60")
    monkeypatch.setenv("RATE_LIMIT_WINDOW_SECONDS", "30")

    settings = Settings(_env_file=None)

    assert settings.rate_limit_requests == 60
    assert settings.rate_limit_window_seconds == 30
