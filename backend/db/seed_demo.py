"""Seed demo people into the DB from the synthetic generator's people.json.

Idempotent (Postgres ON CONFLICT DO NOTHING). Needed before POST /chat:
question.asker_pid has a FK to person. Run:  uv run python -m backend.db.seed_demo
"""

from __future__ import annotations

import json
from pathlib import Path

from sqlalchemy.dialects.postgresql import insert as pg_insert

from backend.api.settings import get_settings
from backend.db.models import Person, PersonIdentity, Team
from backend.db.session import make_engine

PEOPLE_PATH = Path(__file__).parents[2] / "data" / "synthetic" / "generated" / "people.json"


def seed(engine=None, people_path: Path = PEOPLE_PATH) -> int:
    engine = engine or make_engine(get_settings().database_url)
    people = json.loads(people_path.read_text(encoding="utf-8"))
    with engine.begin() as conn:
        for team in sorted({p["team_id"] for p in people if p["team_id"]}):
            conn.execute(
                pg_insert(Team.__table__).on_conflict_do_nothing().values(
                    id=team, name="تیم عملیات" if team == "t-ops" else team
                )
            )
        for p in people:
            conn.execute(
                pg_insert(Person.__table__).on_conflict_do_nothing().values(
                    pid=p["pid"], role=p["role"], team_id=p["team_id"],
                    manager_pid=None,  # resolved below after all rows exist
                    sensitivity=p["sensitivity"], status=p["status"],
                    start_date=p["start_date"],
                )
            )
            conn.execute(
                pg_insert(PersonIdentity.__table__).on_conflict_do_nothing().values(
                    pid=p["pid"], display_name=p["display_name"]
                )
            )
        # manager links (second pass, FK-safe)
        pid_of = {p["internal_id"]: p["pid"] for p in people}
        for p in people:
            if p["manager_internal_id"]:
                conn.execute(
                    Person.__table__.update().where(Person.__table__.c.pid == p["pid"])
                    .values(manager_pid=pid_of[p["manager_internal_id"]])
                )
    return len(people)


def main() -> None:
    n = seed()
    print(f"seeded {n} demo people (idempotent)")


if __name__ == "__main__":
    main()
