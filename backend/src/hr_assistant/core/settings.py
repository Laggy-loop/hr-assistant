"""Application settings (core layer: no feature/platform imports)."""

from __future__ import annotations

import os
from functools import lru_cache
from pathlib import Path

from pydantic import model_validator
from pydantic_settings import BaseSettings, SettingsConfigDict

REPO_ROOT = Path(__file__).resolve().parents[4]  # backend/src/hr_assistant/core/settings.py
DEFAULT_CONFIG_DIR = REPO_ROOT / "config"

VALID_ENVS = ("dev", "test", "demo", "pilot")
# Environments where the demo short-cuts exist (dev routes, /auth/demo-login).
# "development" is the local host default kept alongside "dev".
DEMO_LOGIN_ENVS = ("dev", "development", "test", "demo")


def _read_version() -> str:
    """Single source of truth: the repo VERSION file (§7.2); env APP_VERSION overrides."""
    import os

    override = os.environ.get("APP_VERSION")
    if override:
        return override
    version_file = REPO_ROOT / "VERSION"
    if version_file.exists():
        return version_file.read_text(encoding="utf-8").strip()
    return "0.1.0-alpha"


class Settings(BaseSettings):
    model_config = SettingsConfigDict(env_file=".env", env_file_encoding="utf-8", extra="ignore")

    app_name: str = "HR Assistant"
    version: str = ""
    environment: str = "development"  # dev | test | demo | pilot (§5.1 PLATFORM-STANDARDS)

    # Local-dev default matches infra/docker-compose.yml; overridden via env in deployment.
    database_url: str = "postgresql://hr_assistant:hr_assistant_dev@localhost:5432/hr_assistant"

    log_level: str = "INFO"
    config_dir: str = str(DEFAULT_CONFIG_DIR)
    jwt_secret: str = ""  # dev default in platform/auth; MUST be set outside local dev
    # SRS v0.2.2 §5: identity source seam + token TTLs
    identity_provider: str = "local"  # local | erp | saman (erp/saman = stub, AT-AUTH-06)
    auth_access_ttl_min: int = 15  # FR-AUTH-02: access token TTL (minutes)
    auth_refresh_ttl_days: int = 7  # FR-AUTH-02: refresh token TTL (days)

    @model_validator(mode="after")
    def _fill_version(self) -> Settings:
        # Single source of truth: repo VERSION file (§7.2); APP_VERSION overrides.
        if not self.version:
            self.version = _read_version()
        return self


@lru_cache
def get_settings() -> Settings:
    return Settings()


def load_tunable(relative_path: str) -> dict:
    """Load a tunable YAML from the config dir (CONFIG_DIR env, default repo config/)."""
    import yaml

    override = os.environ.get("CONFIG_DIR")
    base = Path(override) if override else Path(get_settings().config_dir)
    path = base / relative_path
    if not path.exists():
        return {}
    return yaml.safe_load(path.read_text(encoding="utf-8")) or {}
