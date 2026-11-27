"""Golden-item persistence (SRS v0.2.2 §4.2 FR-GT-01): seed from
eval/golden_f1.jsonl (the file stays as seed) + HR-added items.

gold_chunk_ids format: full chunk ids ("doc-leave:v2:ماده-3"); eval treats a
missing version segment ("doc-leave::ماده-3") as a version wildcard.
"""

from __future__ import annotations

import json
from datetime import UTC, datetime
from pathlib import Path
from typing import Any

from sqlalchemy import select
from sqlalchemy.engine import Engine
from sqlalchemy.orm import Session

from hr_assistant.platform.db.models import GoldenItem

KINDS = ("in_scope", "out_of_scope", "adversarial", "personal")


def new_golden_id() -> str:
    import uuid

    return f"g-{uuid.uuid4().hex[:10]}"


def seed_golden_items(engine: Engine, jsonl_path: Path) -> int:
    """Idempotent upsert of the seed file into golden_item. Returns item count."""
    if not Path(jsonl_path).exists():
        return 0
    count = 0
    with Session(engine) as s:
        for line in Path(jsonl_path).read_text(encoding="utf-8").splitlines():
            if not line.strip():
                continue
            item = json.loads(line)
            gid = str(item.get("q_id", "")).strip()
            if not gid:
                continue
            existing = s.get(GoldenItem, gid)
            values = dict(
                question_fa=item["question"],
                expected_status="answered" if item.get("answerable") else "unknown",
                gold_chunk_ids=item.get("gold_chunk_ids") or [],
                gold_answer_fa=item.get("gold_answer_fa"),
                category="company_policy",
                kind=item.get("kind", "in_scope" if item.get("answerable") else "out_of_scope"),
            )
            if existing is None:
                s.add(GoldenItem(id=gid, created_at=datetime.now(UTC), **values))
            else:
                for k, v in values.items():
                    setattr(existing, k, v)
            count += 1
        s.commit()
    return count


def list_items(engine: Engine, kind: str | None = None) -> list[dict[str, Any]]:
    stmt = select(GoldenItem).order_by(GoldenItem.id)
    if kind:
        stmt = stmt.where(GoldenItem.kind == kind)
    with Session(engine) as s:
        rows = s.execute(stmt).scalars().all()
        return [
            {
                "id": g.id,
                "question_fa": g.question_fa,
                "expected_status": g.expected_status,
                "gold_chunk_ids": list(g.gold_chunk_ids or []),
                "gold_answer_fa": g.gold_answer_fa,
                "kind": g.kind,
                "created_by": g.created_by,
            }
            for g in rows
        ]


def add_item(
    engine: Engine,
    question_fa: str,
    expected_status: str,
    kind: str,
    gold_chunk_ids: list[str] | None = None,
    gold_answer_fa: str | None = None,
    created_by: str | None = None,
    category: str = "company_policy",
) -> dict[str, Any]:
    """FR-GT-01: HR adds an item ('add to golden set' button)."""
    if kind not in KINDS:
        raise ValueError(f"kind must be one of {KINDS}")
    if expected_status not in ("answered", "unknown"):
        raise ValueError("expected_status must be answered | unknown")
    with Session(engine) as s:
        duplicate = s.execute(
            select(GoldenItem.id).where(GoldenItem.question_fa == question_fa)
        ).scalar_one_or_none()
        if duplicate:
            raise ValueError(f"question already in the golden set ({duplicate})")
        g = GoldenItem(
            id=new_golden_id(),
            question_fa=question_fa,
            expected_status=expected_status,
            gold_chunk_ids=gold_chunk_ids or [],
            gold_answer_fa=gold_answer_fa,
            category=category,
            kind=kind,
            created_by=created_by,
        )
        s.add(g)
        s.commit()
        return {"id": g.id, "question_fa": question_fa, "kind": kind}
