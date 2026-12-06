"""Settings defaults that other parts rely on."""

from datetime import UTC, date, datetime

import pytest

from app.settings import Settings, as_of, today_in_zurich


def test_nebius_base_url_default_is_token_factory(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.delenv("NEBIUS_BASE_URL", raising=False)
    assert Settings(_env_file=None).nebius_base_url == "https://api.tokenfactory.nebius.com/v1/"


def test_as_of_uses_configured_date() -> None:
    assert as_of(Settings(_env_file=None, as_of_date=date(2026, 12, 5))) == date(2026, 12, 5)


def test_as_of_defaults_to_today_in_zurich() -> None:
    assert as_of(Settings(_env_file=None, as_of_date=None)) == today_in_zurich()


@pytest.mark.parametrize(
    "utc,zurich",
    [
        # CL-20: 00:08 in Zurich on 06.12 is 05.12 in UTC; a 65th birthday that day counted 64.
        (datetime(2026, 12, 5, 23, 8, tzinfo=UTC), date(2026, 12, 6)),
        (datetime(2026, 12, 5, 22, 59, tzinfo=UTC), date(2026, 12, 5)),
        # Summer time: two hours ahead of UTC.
        (datetime(2026, 7, 1, 22, 30, tzinfo=UTC), date(2026, 7, 2)),
        (datetime(2026, 7, 1, 21, 59, tzinfo=UTC), date(2026, 7, 1)),
    ],
)
def test_today_is_the_date_in_zurich_not_utc(utc: datetime, zurich: date) -> None:
    assert today_in_zurich(utc) == zurich


def test_sqlalchemy_style_url_is_accepted() -> None:
    # .env.example writes postgresql+psycopg://...; psycopg itself only accepts postgresql://
    s = Settings(database_url="postgresql+psycopg://u:p@localhost:5432/db?sslmode=require")
    assert s.database_url == "postgresql://u:p@localhost:5432/db?sslmode=require"


def test_plain_url_is_unchanged() -> None:
    url = "postgresql://u:p@host/db?sslmode=require&channel_binding=require"
    assert Settings(database_url=url).database_url == url
