"""Shared pytest configuration for backend/tests.

The integration tests talk to their OWN database on the local dev Postgres
(`hr_test` - the name CI uses), never to the dev stack's database: that one
holds real-embedded chunks and the seeded demo data, and a test run would wipe
it or mix mock vectors into it (which the retrieval guard refuses).

`make test` creates the database first (scripts/ensure_db.py). An explicitly
exported DATABASE_URL always wins (CI); TEST_DATABASE_URL overrides the default.
"""

from __future__ import annotations

import os
import warnings

from sqlalchemy import create_engine
from sqlalchemy.engine import make_url
from sqlalchemy.exc import SQLAlchemyError

DEFAULT_TEST_DB_URL = "postgresql://hr_assistant:hr_assistant_dev@localhost:5432/hr_test"


def _warn_if_unreachable(url) -> None:
    """A skipped integration suite looks like a green one - say it out loud."""
    try:
        create_engine(url, connect_args={"connect_timeout": 3}).connect().close()
    except SQLAlchemyError as exc:
        warnings.warn(
            f"INTEGRATION TESTS WILL BE SKIPPED: test database {url.database} is not "
            f"reachable at {url.host}:{url.port} ({type(exc).__name__}). Start the dev "
            "Postgres (docker start hr-postgres) and run `make test`, which creates it.",
            stacklevel=1,
        )


_url = os.environ.get("DATABASE_URL") or os.environ.get("TEST_DATABASE_URL")
os.environ["DATABASE_URL"] = _url or DEFAULT_TEST_DB_URL
_warn_if_unreachable(make_url(os.environ["DATABASE_URL"]))
