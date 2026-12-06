"""Runtime settings from the repo-root .env (optional) and environment variables."""

from datetime import date, datetime
from functools import cache
from pathlib import Path
from zoneinfo import ZoneInfo

from pydantic import field_validator
from pydantic_settings import BaseSettings, SettingsConfigDict

ROOT_ENV = Path(__file__).resolve().parents[3] / ".env"
# The pharmacies are in Switzerland: "today" is the date in Zurich, not the server's UTC date
# (between midnight and 01:00, 02:00 in summer, UTC is still on the day before).
ZURICH = ZoneInfo("Europe/Zurich")


class Settings(BaseSettings):
    model_config = SettingsConfigDict(env_file=ROOT_ENV, extra="ignore")

    database_url: str = ""
    nebius_api_key: str = ""
    nebius_base_url: str = "https://api.tokenfactory.nebius.com/v1/"
    nebius_vlm_model: str = ""
    nebius_llm_model: str = ""
    nebius_llm_fast_model: str = ""
    embed_model: str = ""
    embed_dim: int = 1024
    cors_origins: list[str] = ["http://localhost:3000"]
    # Reference date for "today" (AS_OF_DATE); the demo pins it to 2026-12-05.
    as_of_date: date | None = None

    @field_validator("database_url")
    @classmethod
    def _psycopg_scheme(cls, url: str) -> str:
        """Accept the SQLAlchemy form from .env.example; psycopg needs plain postgresql://."""
        return url.replace("postgresql+psycopg://", "postgresql://", 1)


@cache
def get_settings() -> Settings:
    return Settings()


def today_in_zurich(now: datetime | None = None) -> date:
    """The calendar date in Zurich at `now` (default: this moment)."""
    return (now or datetime.now(ZURICH)).astimezone(ZURICH).date()


def as_of(settings: Settings | None = None) -> date:
    """The date answers are computed for: AS_OF_DATE if set, else today in Zurich."""
    return (settings or get_settings()).as_of_date or today_in_zurich()
