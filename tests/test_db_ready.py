"""Tests for database readiness helper."""

import pytest

from pis.db.ready import check_db_ready


@pytest.mark.integration
def test_check_db_ready_true_with_docker_up() -> None:
    assert check_db_ready() is True


def test_check_db_ready_false_with_bad_url() -> None:
    bad_url = "postgresql+psycopg2://nobody:wrong@127.0.0.1:1/missing"
    assert check_db_ready(database_url=bad_url) is False
