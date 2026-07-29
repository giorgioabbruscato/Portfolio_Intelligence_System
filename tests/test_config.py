"""Unit tests for application settings."""

import pytest

from pis.config import Settings


def test_settings_reads_database_url_from_env(monkeypatch: pytest.MonkeyPatch) -> None:
    expected = "postgresql+psycopg2://user:pass@localhost:5432/testdb"
    monkeypatch.setenv("DATABASE_URL", expected)
    monkeypatch.delenv("OPENAI_API_KEY", raising=False)

    settings = Settings(_env_file=None)

    assert settings.database_url == expected
