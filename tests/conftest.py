"""Shared pytest fixtures for Portfolio Intelligence System.

Use @pytest.mark.integration for tests that need the Docker DB.
Default `pytest -q` excludes them via addopts (`not integration`);
run DB tests with `pytest -m integration` (see pyproject.toml).
"""
