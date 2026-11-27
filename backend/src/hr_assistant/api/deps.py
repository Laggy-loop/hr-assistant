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
    """Process-wide LLM adapter (FR-LLM-12: one adapter = one client per process).

    Delegates to the platform singleton, so the app factory (app.state) and
    every feature dependency share the same instance. Raises on an
    unconfigured provider outside the test env (AT-LLM-02)."""
    from hr_assistant.platform.llm.adapter import get_llm_adapter as _singleton

    return _singleton()
