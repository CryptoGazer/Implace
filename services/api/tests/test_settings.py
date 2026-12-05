"""Settings defaults that other parts rely on."""

from datetime import date

import pytest

from app.settings import Settings, as_of


def test_nebius_base_url_default_is_token_factory(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.delenv("NEBIUS_BASE_URL", raising=False)
    assert Settings(_env_file=None).nebius_base_url == "https://api.tokenfactory.nebius.com/v1/"


def test_as_of_uses_configured_date() -> None:
    assert as_of(Settings(_env_file=None, as_of_date=date(2026, 12, 5))) == date(2026, 12, 5)


def test_as_of_defaults_to_today() -> None:
    assert as_of(Settings(_env_file=None, as_of_date=None)) == date.today()
