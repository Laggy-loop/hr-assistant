"""Application settings loaded from environment variables (.env supported).

Every value here is local-dev plumbing; nothing is presented as a validated result.
"""

from functools import lru_cache

from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    model_config = SettingsConfigDict(env_file=".env", env_file_encoding="utf-8", extra="ignore")

    app_name: str = "HR Assistant"
    version: str = "0.1.0"
    environment: str = "development"  # development | test | demo | pilot

    # Local-dev default matches infra/docker-compose.yml; overridden via env in deployment.
    database_url: str = "postgresql://hr_assistant:hr_assistant_dev@localhost:5432/hr_assistant"

    log_level: str = "INFO"


@lru_cache
def get_settings() -> Settings:
    return Settings()
