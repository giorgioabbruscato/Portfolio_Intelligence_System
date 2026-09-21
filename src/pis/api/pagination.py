"""Shared list pagination query params (§32.3).

Code defaults (not env): ``GET /decisions``, metrics history, and
``GET /alerts/events`` cap results unless the caller pages with ``offset``.
Export endpoints stay unpaged (full dump).
"""

from __future__ import annotations

from typing import Annotated

from fastapi import Query

DEFAULT_LIST_LIMIT = 50
MAX_LIST_LIMIT = 200

ListLimitQuery = Annotated[
    int,
    Query(
        ge=1,
        le=MAX_LIST_LIMIT,
        description=(
            f"Max rows to return (default {DEFAULT_LIST_LIMIT}, "
            f"max {MAX_LIST_LIMIT})"
        ),
    ),
]
ListOffsetQuery = Annotated[
    int,
    Query(
        ge=0,
        description="Rows to skip (page past the default cap with offset)",
    ),
]
