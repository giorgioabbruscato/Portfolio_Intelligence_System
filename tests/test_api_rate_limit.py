"""Verifica §30: rate limit on write/advise → 429; /health excluded; docs aligned."""

from __future__ import annotations

from pathlib import Path
from unittest.mock import MagicMock, patch

from fastapi.testclient import TestClient
from starlette.requests import Request

from pis.api.main import create_app
from pis.api.rate_limit import SlidingWindowCounter, client_rate_limit_key
from pis.config import Settings
from pis.models.user import hash_api_key

ROOT = Path(__file__).resolve().parents[1]


def _settings(*, limit: int, window: int = 60) -> Settings:
    return Settings(
        _env_file=None,
        database_url="postgresql+psycopg2://u:p@localhost/db",
        rate_limit_requests=limit,
        rate_limit_window_seconds=window,
    )


def _http_request(*, api_key: str | None = None, host: str = "203.0.113.10") -> Request:
    headers: list[tuple[bytes, bytes]] = []
    if api_key is not None:
        headers.append((b"x-api-key", api_key.encode("utf-8")))
    scope = {
        "type": "http",
        "asgi": {"version": "3.0"},
        "http_version": "1.1",
        "method": "POST",
        "scheme": "http",
        "path": "/assets",
        "raw_path": b"/assets",
        "query_string": b"",
        "headers": headers,
        "client": (host, 12345),
        "server": ("testserver", 80),
    }
    return Request(scope)


def test_client_rate_limit_key_is_sha256_digest_not_plaintext() -> None:
    """Verifica §32.2: bucket id is SHA-256 digest; plaintext key never appears."""
    raw = "plaintext-secret-api-key"
    key = client_rate_limit_key(_http_request(api_key=raw))
    digest = hash_api_key(raw)
    assert key == f"key:{digest}"
    assert raw not in key
    assert "plaintext" not in key


def test_client_rate_limit_key_falls_back_to_ip_without_header() -> None:
    key = client_rate_limit_key(_http_request(host="198.51.100.7"))
    assert key == "ip:198.51.100.7"


def test_hashed_api_key_buckets_are_independent() -> None:
    """Same digest for the same key; different keys do not share a window."""
    counter = SlidingWindowCounter(max_requests=2, window_seconds=60.0)
    now = 2000.0
    alice = client_rate_limit_key(_http_request(api_key="alice-key"))
    bob = client_rate_limit_key(_http_request(api_key="bob-key"))
    assert alice != bob
    assert counter.allow(alice, now=now) is True
    assert counter.allow(alice, now=now + 0.1) is True
    assert counter.allow(alice, now=now + 0.2) is False
    assert counter.allow(bob, now=now + 0.3) is True
    stored = " ".join(counter._hits.keys())
    assert "alice-key" not in stored
    assert "bob-key" not in stored


def test_sliding_window_allows_n_then_blocks() -> None:
    counter = SlidingWindowCounter(max_requests=3, window_seconds=60.0)
    now = 1000.0
    assert counter.allow("ip:test", now=now) is True
    assert counter.allow("ip:test", now=now + 0.1) is True
    assert counter.allow("ip:test", now=now + 0.2) is True
    assert counter.allow("ip:test", now=now + 0.3) is False
    # After the window, allow again.
    assert counter.allow("ip:test", now=now + 60.1) is True


def test_n_plus_one_write_requests_return_429_health_ok() -> None:
    """Verifica: N+1 rapid write requests → 429 on protected route; health ok."""
    limit = 3
    settings = _settings(limit=limit)
    fake_engine = MagicMock()
    app = create_app(settings=settings, engine=fake_engine)

    with patch("pis.api.main.check_db_ready", return_value=True):
        with TestClient(app) as client:
            statuses: list[int] = []
            for _ in range(limit + 1):
                # Invalid body → 422 from validation (no DB needed); still counts as write.
                response = client.post("/assets", json={})
                statuses.append(response.status_code)

            assert all(code != 429 for code in statuses[:limit])
            assert statuses[limit] == 429
            detail = client.post("/assets", json={})
            assert detail.status_code == 429
            assert detail.json()["detail"] == "Rate limit exceeded"
            assert "Retry-After" in detail.headers

            health = client.get("/health")
            assert health.status_code == 200
            assert health.json()["status"] == "ok"

            for _ in range(limit + 5):
                assert client.get("/health").status_code == 200


def test_rate_limit_with_api_key_header_still_429() -> None:
    """Verifica §32.2: hashed bucket does not change 429 write/advise behavior."""
    limit = 3
    settings = _settings(limit=limit)
    fake_engine = MagicMock()
    app = create_app(settings=settings, engine=fake_engine)
    headers = {"X-API-Key": "operator-secret"}

    with TestClient(app) as client:
        statuses: list[int] = []
        for _ in range(limit + 1):
            statuses.append(client.post("/assets", json={}, headers=headers).status_code)
        assert all(code != 429 for code in statuses[:limit])
        assert statuses[limit] == 429
        blocked = client.post("/assets", json={}, headers=headers)
        assert blocked.status_code == 429
        assert blocked.json()["detail"] == "Rate limit exceeded"
        assert "Retry-After" in blocked.headers
        # A different key is a different hashed bucket.
        other = client.post("/assets", json={}, headers={"X-API-Key": "other-secret"})
        assert other.status_code != 429


def test_rate_limit_disabled_by_default_allows_many_writes() -> None:
    settings = _settings(limit=0)
    fake_engine = MagicMock()
    app = create_app(settings=settings, engine=fake_engine)
    with TestClient(app) as client:
        for _ in range(20):
            response = client.post("/assets", json={})
            assert response.status_code != 429


def test_get_reads_not_rate_limited() -> None:
    settings = _settings(limit=2)
    fake_engine = MagicMock()
    app = create_app(settings=settings, engine=fake_engine)
    with TestClient(app) as client:
        for _ in range(10):
            # Root is GET — not in write/advise method set.
            assert client.get("/").status_code == 200


def test_rate_limit_docs_api_user_guide_configuration() -> None:
    """Verifica: limiti documentati in api e user-guide (+ configuration / .env.example)."""
    api = (ROOT / "docs" / "api.md").read_text(encoding="utf-8")
    guide = (ROOT / "docs" / "user-guide.md").read_text(encoding="utf-8")
    config = (ROOT / "docs" / "configuration.md").read_text(encoding="utf-8")
    env_example = (ROOT / ".env.example").read_text(encoding="utf-8")

    assert "429" in api
    assert "RATE_LIMIT_REQUESTS" in api or "rate limit" in api.lower()
    assert "/health" in api.lower()
    assert "never" in api.lower() or "excluded" in api.lower() or "not" in api.lower()

    assert "429" in guide
    assert "rate" in guide.lower()
    assert "health" in guide.lower()

    assert "RATE_LIMIT_REQUESTS" in config
    assert "RATE_LIMIT_WINDOW_SECONDS" in config
    assert "429" in config

    assert "RATE_LIMIT_REQUESTS=0" in env_example
    assert "RATE_LIMIT_WINDOW_SECONDS" in env_example

    assert "SHA-256" in api or "digest" in api.lower()
    assert "plaintext" in api.lower()
    assert "SHA-256" in config or "digest" in config.lower()
    deploy = (ROOT / "docs" / "deploy.md").read_text(encoding="utf-8")
    architecture = (ROOT / "docs" / "architecture.md").read_text(encoding="utf-8")
    assert "hash" in deploy.lower() or "digest" in deploy.lower()
    assert "hash" in architecture.lower() or "digest" in architecture.lower()
    assert "hash" in guide.lower() or "digest" in guide.lower()
