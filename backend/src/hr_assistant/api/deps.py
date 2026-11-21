"""Shared FastAPI dependencies (PLATFORM-STANDARDS §1 api/).

Auth dependencies live in platform/auth.py so feature routers never import the
api composition layer (import-linter layered contract).
"""

from __future__ import annotations

from functools import lru_cache
from typing import Any

from sqlalchemy.engine import Engine

from hr_assistant.core.settings import Settings, get_settings
from hr_assistant.platform.db.session import make_engine


@lru_cache
def _engine_singleton() -> Engine:
    return make_engine(get_settings().database_url)


def get_engine() -> Engine:
    return _engine_singleton()


def get_settings_dep() -> Settings:
    return get_settings()


def get_llm_adapter() -> Any:
    """Build the LLM adapter per request (provider/keys from env)."""
    from hr_assistant.platform.llm.adapter import LLMAdapter

    return LLMAdapter()
