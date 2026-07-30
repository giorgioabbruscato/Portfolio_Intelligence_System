"""Shared pytest fixtures for Portfolio Intelligence System.

Use @pytest.mark.integration for tests that need the Docker DB.
Default `pytest -q` excludes them via addopts (`not integration`);
run DB tests with `pytest -m integration` (see pyproject.toml).
"""

from __future__ import annotations

from collections.abc import Sequence

import pytest
from sqlalchemy import Table
from sqlalchemy.engine import Engine
from sqlalchemy.schema import MetaData

from pis.models.audit_log import AuditLog
from pis.models.base import Base
from pis.models.user import User

_original_create_all = MetaData.create_all


def _create_all_with_audit_log(
    self: MetaData,
    bind: Engine | None = None,
    *,
    tables: Sequence[Table] | None = None,
    checkfirst: bool = True,
    **kwargs: object,
) -> None:
    """Ensure ``users`` + ``audit_log`` exist when API write paths are under test.

    Many unit tests create a subset of tables on SQLite. Advise/confirm/holdings
    mutations now append ``audit_log`` rows (FK → ``users``), so selective
    ``create_all(tables=…)`` must include those tables when holdings/portfolios
    (or other write targets) are present.
    """
    if self is Base.metadata and tables is not None:
        ordered = list(tables)
        names = {t.name for t in ordered}
        needs_audit = bool(
            names
            & {
                "holdings",
                "portfolios",
                "assets",
                "journal_entries",
                "audit_log",
            }
        )
        if needs_audit:
            if "users" not in names:
                ordered.insert(0, User.__table__)
                names.add("users")
            if "audit_log" not in names:
                ordered.append(AuditLog.__table__)
        return _original_create_all(
            self,
            bind,
            tables=ordered,
            checkfirst=checkfirst,
            **kwargs,
        )
    return _original_create_all(
        self,
        bind,
        tables=tables,
        checkfirst=checkfirst,
        **kwargs,
    )


@pytest.fixture(scope="session", autouse=True)
def _patch_create_all_for_audit_log() -> None:
    MetaData.create_all = _create_all_with_audit_log  # type: ignore[method-assign]
    try:
        yield
    finally:
        MetaData.create_all = _original_create_all  # type: ignore[method-assign]
