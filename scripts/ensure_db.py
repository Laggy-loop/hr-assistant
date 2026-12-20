"""Create (or recreate) the PostgreSQL database the integration tests use.

`make test` calls it so the integration tests get their OWN database on the
local dev Postgres - `hr_test`, the name CI uses - instead of the dev stack's
database, and so every run starts from an empty database exactly like CI (no
state left by an earlier run or an older schema).

Usage:
  python scripts/ensure_db.py [database-url] [--recreate]

--recreate drops the database first. The url defaults to $DATABASE_URL, else
the local test database. Exit code 0 when the database exists or was created,
and also when the server is unreachable (a warning is printed; the integration
tests then skip themselves); 2 when the request is refused or impossible.
"""

from __future__ import annotations

import os
import re
import sys

from sqlalchemy import create_engine, text
from sqlalchemy.engine import URL, make_url
from sqlalchemy.exc import OperationalError, ProgrammingError

DEFAULT_TEST_DB_URL = (
    "postgresql://hr_assistant:hr_assistant_dev@localhost:5432/hr_test"
)
_SAFE_NAME = re.compile(r"^[A-Za-z0-9_]+$")
# never dropped, whatever the caller asks for
_NEVER_DROPPED = {"postgres", "hr_assistant"}


def ensure_database(url: URL, recreate: bool = False) -> str:
    """Create `url.database` when missing (or after dropping it). Returns
    "created" or "exists".

    Raises ValueError on an unusable name and OperationalError when the server
    cannot be reached (the caller decides whether that is fatal).
    """
    name = url.database or ""
    if not _SAFE_NAME.match(name):
        raise ValueError(f"database name {name!r} must match {_SAFE_NAME.pattern}")
    if recreate and name in _NEVER_DROPPED:
        raise ValueError(f"refusing to drop database {name!r}")
    admin = create_engine(
        url.set(database="postgres"),
        isolation_level="AUTOCOMMIT",
        connect_args={"connect_timeout": 5},
    )
    try:
        with admin.connect() as conn:
            if recreate:
                conn.execute(text(f'DROP DATABASE IF EXISTS "{name}" WITH (FORCE)'))
            exists = (
                conn.execute(
                    text("SELECT 1 FROM pg_database WHERE datname = :name"),
                    {"name": name},
                ).scalar()
                is not None
            )
            if not exists:
                conn.execute(text(f'CREATE DATABASE "{name}"'))
                return "created"
            return "exists"
    finally:
        admin.dispose()


def main() -> int:
    args = [arg for arg in sys.argv[1:] if not arg.startswith("--")]
    recreate = "--recreate" in sys.argv[1:]
    raw = args[0] if args else os.environ.get("DATABASE_URL")
    url = make_url(raw or DEFAULT_TEST_DB_URL)
    try:
        state = ensure_database(url, recreate=recreate)
    except (ValueError, ProgrammingError) as exc:
        print(f"ERROR: cannot ensure the test database: {exc}", file=sys.stderr)
        return 2
    except OperationalError as exc:
        print(
            f"WARNING: PostgreSQL at {url.host}:{url.port} is not reachable "
            f"({type(exc.orig).__name__}) - the integration tests will be skipped.",
            file=sys.stderr,
        )
        return 0
    print(f"test database {url.database} on {url.host}:{url.port}: {state}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
