"""Verifica §26: POST /holdings/import dry-run vs apply; auth; error report."""

from __future__ import annotations

from fastapi.testclient import TestClient
from sqlalchemy import create_engine, func, select
from sqlalchemy.orm import sessionmaker
from sqlalchemy.pool import StaticPool

from pis.api.deps import API_KEY_HEADER
from pis.api.main import create_app
from pis.config import Settings, get_settings
from pis.models.asset import Asset
from pis.models.base import Base
from pis.models.holding import Holding
from pis.models.portfolio import DEFAULT_PORTFOLIO_ID, Portfolio
from pis.models.user import User

CSV_OK = b"ticker,quantity,avg_cost,portfolio_id\nVWCE,10.5,80.25,default\nAAPL,2,190.0,default\n"
CSV_WITH_BAD = (
    b"ticker,quantity,avg_cost\n"
    b"VWCE,10,100\n"
    b"BAD,-1,50\n"
)


def _sqlite_client(*, settings: Settings | None = None):
    engine = create_engine(
        "sqlite://",
        connect_args={"check_same_thread": False},
        poolclass=StaticPool,
    )
    tables = [User.__table__, Portfolio.__table__, Asset.__table__, Holding.__table__]
    Base.metadata.create_all(engine, tables=tables)
    factory = sessionmaker(bind=engine, autoflush=False, autocommit=False)
    seed = factory()
    seed.add(Portfolio(id=DEFAULT_PORTFOLIO_ID, name="Default", base_currency="USD"))
    seed.commit()
    seed.close()
    app = create_app(settings=settings or get_settings(), engine=engine)
    return engine, app


def test_import_dry_run_does_not_write_db() -> None:
    engine, app = _sqlite_client()
    try:
        with TestClient(app) as client:
            response = client.post(
                "/holdings/import",
                params={"dry_run": "true"},
                files={"file": ("holdings.csv", CSV_OK, "text/csv")},
            )
        assert response.status_code == 200
        body = response.json()
        assert body["dry_run"] is True
        assert body["applied_count"] == 0
        assert body["planned_count"] == 2
        assert body["error_count"] == 0
        statuses = {r["status"] for r in body["rows"]}
        assert statuses == {"would_create"}

        with engine.connect() as conn:
            assert conn.execute(select(func.count()).select_from(Holding)).scalar() == 0
            assert conn.execute(select(func.count()).select_from(Asset)).scalar() == 0
    finally:
        engine.dispose()


def test_import_apply_creates_and_updates_holdings() -> None:
    engine, app = _sqlite_client()
    try:
        with TestClient(app) as client:
            created = client.post(
                "/holdings/import",
                params={"dry_run": "false"},
                files={"file": ("holdings.csv", CSV_OK, "text/csv")},
            )
            assert created.status_code == 200
            body = created.json()
            assert body["dry_run"] is False
            assert body["applied_count"] == 2
            assert body["planned_count"] == 0
            assert {r["status"] for r in body["rows"]} == {"created"}

            holdings = client.get("/holdings", params={"portfolio_id": "default"})
            assert holdings.status_code == 200
            by_qty = {h["quantity"] for h in holdings.json()}
            assert by_qty == {10.5, 2.0}

            updated_csv = (
                b"ticker,quantity,avg_cost\n"
                b"VWCE,12.0,81.0\n"
            )
            updated = client.post(
                "/holdings/import",
                params={"dry_run": "false", "portfolio_id": "default"},
                files={"file": ("holdings.csv", updated_csv, "text/csv")},
            )
            assert updated.status_code == 200
            assert updated.json()["applied_count"] == 1
            assert updated.json()["rows"][0]["status"] == "updated"

            holdings_after = client.get("/holdings", params={"portfolio_id": "default"})
            vwce = next(
                h
                for h in holdings_after.json()
                if h["quantity"] == 12.0 or h["avg_cost"] == 81.0
            )
            assert vwce["quantity"] == 12.0
            assert vwce["avg_cost"] == 81.0
    finally:
        engine.dispose()


def test_import_reports_per_row_errors_and_skips_invalid_on_apply() -> None:
    engine, app = _sqlite_client()
    try:
        with TestClient(app) as client:
            response = client.post(
                "/holdings/import",
                params={"dry_run": "false", "portfolio_id": "default"},
                files={"file": ("holdings.csv", CSV_WITH_BAD, "text/csv")},
            )
        assert response.status_code == 200
        body = response.json()
        assert body["applied_count"] == 1
        assert body["error_count"] >= 1
        assert any(r["status"] == "created" and r["ticker"] == "VWCE" for r in body["rows"])
        assert any(r["status"] == "error" for r in body["rows"])
        assert body["errors"]

        with engine.connect() as conn:
            assert conn.execute(select(func.count()).select_from(Holding)).scalar() == 1
    finally:
        engine.dispose()


def test_import_requires_api_key_when_configured() -> None:
    settings = Settings(
        _env_file=None,
        database_url="postgresql+psycopg2://u:p@localhost/db",
        pis_api_key="import-secret",
    )
    engine, app = _sqlite_client(settings=settings)
    try:
        with TestClient(app) as client:
            denied = client.post(
                "/holdings/import",
                params={"dry_run": "true"},
                files={"file": ("holdings.csv", CSV_OK, "text/csv")},
            )
            assert denied.status_code == 401

            allowed = client.post(
                "/holdings/import",
                params={"dry_run": "true"},
                files={"file": ("holdings.csv", CSV_OK, "text/csv")},
                headers={API_KEY_HEADER: "import-secret"},
            )
            assert allowed.status_code == 200
            assert allowed.json()["dry_run"] is True
            assert allowed.json()["applied_count"] == 0
    finally:
        engine.dispose()


def test_import_unknown_portfolio_is_row_error_without_writes() -> None:
    engine, app = _sqlite_client()
    csv_bytes = b"ticker,quantity,avg_cost,portfolio_id\nAAPL,1,10,missing-pf\n"
    try:
        with TestClient(app) as client:
            response = client.post(
                "/holdings/import",
                params={"dry_run": "false"},
                files={"file": ("holdings.csv", csv_bytes, "text/csv")},
            )
        assert response.status_code == 200
        body = response.json()
        assert body["applied_count"] == 0
        assert body["rows"][0]["status"] == "error"
        assert "portfolio not found" in (body["rows"][0]["message"] or "")

        with engine.connect() as conn:
            assert conn.execute(select(func.count()).select_from(Holding)).scalar() == 0
    finally:
        engine.dispose()
