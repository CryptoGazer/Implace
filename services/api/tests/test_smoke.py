"""Smoke test: every top-level package of the API imports."""

import importlib

import pytest


@pytest.mark.parametrize("name", ["app", "contracts", "engine", "rules", "updater"])
def test_packages_import(name: str) -> None:
    importlib.import_module(name)
