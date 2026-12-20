"""Seed demo people into the DB from the synthetic generator's people.json.

Idempotent (Postgres ON CONFLICT DO NOTHING). Needed before POST /chat:
question.asker_pid has a FK to person. Run:  uv run python -m backend.db.seed_demo
"""

from __future__ import annotations

import json
from pathlib import Path

from sqlalchemy import update
from sqlalchemy.dialects.postgresql import insert as pg_insert
from sqlalchemy.engine import Engine

from hr_assistant.core.settings import REPO_ROOT, get_settings
from hr_assistant.platform.db.models import Person, PersonIdentity, Team
from hr_assistant.platform.db.session import make_engine

# Resolved from the repo root, never the working directory: inside the api
# container the CWD is /app/backend while the generated data is mounted at
# /app/data/synthetic (REPO_ROOT = /app there).
PEOPLE_PATH = REPO_ROOT / "data" / "synthetic" / "generated" / "people.json"


def seed(engine: Engine | None = None, people_path: Path = PEOPLE_PATH) -> int:
    engine = engine or make_engine(get_settings().database_url)
    people = json.loads(people_path.read_text(encoding="utf-8"))
    with engine.begin() as conn:
        for team in sorted({p["team_id"] for p in people if p["team_id"]}):
            conn.execute(
                pg_insert(Team)
                .on_conflict_do_nothing()
                .values(id=team, name="تیم عملیات" if team == "t-ops" else team)
            )
        for p in people:
            conn.execute(
                pg_insert(Person)
                .on_conflict_do_nothing()
                .values(
                    pid=p["pid"],
                    role=p["role"],
                    team_id=p["team_id"],
                    manager_pid=None,  # resolved below after all rows exist
                    sensitivity=p["sensitivity"],
                    status=p["status"],
                    start_date=p["start_date"],
                )
            )
            conn.execute(
                pg_insert(PersonIdentity)
                .on_conflict_do_nothing()
                .values(pid=p["pid"], display_name=p["display_name"])
            )
        # manager links (second pass, FK-safe)
        pid_of = {p["internal_id"]: p["pid"] for p in people}
        for p in people:
            if p["manager_internal_id"]:
                conn.execute(
                    update(Person)
                    .where(Person.pid == p["pid"])
                    .values(manager_pid=pid_of[p["manager_internal_id"]])
                )
    return len(people)


def main() -> None:
    n = seed()
    print(f"seeded {n} demo people (idempotent)")


if __name__ == "__main__":
    main()
