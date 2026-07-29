"""Smoke tests for package bootstrap."""

from pis import __version__


def test_package_version() -> None:
    assert __version__
    assert isinstance(__version__, str)
