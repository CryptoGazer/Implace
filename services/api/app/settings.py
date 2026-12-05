"""Runtime settings from the repo-root .env (optional) and environment variables."""

from functools import cache
from pathlib import Path

from pydantic_settings import BaseSettings, SettingsConfigDict

ROOT_ENV = Path(__file__).resolve().parents[3] / ".env"


class Settings(BaseSettings):
    model_config = SettingsConfigDict(env_file=ROOT_ENV, extra="ignore")

    database_url: str = ""
    nebius_api_key: str = ""
    nebius_base_url: str = "https://api.studio.nebius.com/v1/"
    nebius_vlm_model: str = ""
    nebius_llm_model: str = ""
    nebius_llm_fast_model: str = ""
    embed_model: str = ""
    embed_dim: int = 1024
    cors_origins: list[str] = ["http://localhost:3000"]


@cache
def get_settings() -> Settings:
    return Settings()
