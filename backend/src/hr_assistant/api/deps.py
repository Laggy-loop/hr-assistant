"""Shared FastAPI dependencies (PLATFORM-STANDARDS §1 api/)."""

from __future__ import annotations

from functools import lru_cache
from typing import TYPE_CHECKING

from sqlalchemy.engine import Engine

from hr_assistant.core.settings import Settings, get_settings
from hr_assistant.platform.db.session import make_engine

if TYPE_CHECKING:
    from hr_assistant.platform.llm.adapter import LLMAdapter


@lru_cache
def _engine_singleton() -> Engine:
    return make_engine(get_settings().database_url)


def get_engine() -> Engine:
    return _engine_singleton()


def get_settings_dep() -> Settings:
    return get_settings()


def get_llm_adapter() -> LLMAdapter:
    """Build the LLM adapter per request (provider/keys from env)."""
    from hr_assistant.platform.llm.adapter import LLMAdapter

    return LLMAdapter()
