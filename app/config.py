from functools import lru_cache

from pydantic import Field
from pydantic_settings import BaseSettings, SettingsConfigDict

# Column sizes of the links table (app/models.py). Inputs are checked against
# them, so an oversized value fails validation instead of hitting the database.
MAX_CODE_LENGTH = 16
MAX_URL_LENGTH = 2048


class Settings(BaseSettings):
    """Runtime configuration, overridable via SHORTLINK_* env vars or a .env file."""

    model_config = SettingsConfigDict(env_prefix="SHORTLINK_", env_file=".env", extra="ignore")

    database_url: str = "sqlite:///./shortlink.db"
    base_url: str = "http://localhost:8000"
    code_length: int = Field(default=7, ge=4, le=MAX_CODE_LENGTH)
    version: str = "dev"


@lru_cache
def get_settings() -> Settings:
    return Settings()
