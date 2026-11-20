"""Engine/session helpers (M1). Sync SQLAlchemy against Postgres+pgvector."""

from __future__ import annotations

from collections.abc import Iterator
from contextlib import contextmanager
from functools import lru_cache

from sqlalchemy import create_engine
from sqlalchemy.engine import Engine
from sqlalchemy.orm import Session, sessionmaker

from hr_assistant.core.settings import get_settings
from hr_assistant.platform.db.models import Base


def make_engine(database_url: str | None = None) -> Engine:
    url = database_url or get_settings().database_url
    return create_engine(url, pool_pre_ping=True)


@lru_cache
def get_engine() -> Engine:
    """Process-wide engine for API dependency injection (DB adapter boundary)."""
    return make_engine(get_settings().database_url)


def create_all(engine: Engine) -> None:
    """Test/bootstrap convenience; production schema goes through Alembic."""
    Base.metadata.create_all(engine)


@contextmanager
def session_scope(engine: Engine) -> Iterator[Session]:
    session = sessionmaker(bind=engine, expire_on_commit=False)()
    try:
        yield session
        session.commit()
    except Exception:
        session.rollback()
        raise
    finally:
        session.close()
