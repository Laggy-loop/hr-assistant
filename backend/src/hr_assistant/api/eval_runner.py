"""Console eval runner (§6.2 screen 6): golden-set retrieval metrics.

Runs the ACTIVE-version retrieval eval (phase v2 semantics) in-process —
no re-ingestion; assumes the corpus is already ingested by earlier runs
(make eval performs the full v1→v2 flow with reports).
"""

from __future__ import annotations

import json
from pathlib import Path
from typing import Any

from sqlalchemy import create_engine, select
from sqlalchemy.engine import Engine
from sqlalchemy.orm import Session

from hr_assistant.core.settings import get_settings
from hr_assistant.features.qa.adapters.embeddings import get_embedding_provider
from hr_assistant.features.qa.adapters.retrieve import retrieve

REPO_ROOT = Path(__file__).resolve().parents[3]


def run_retrieval_eval(engine: Engine | None = None, top_k: int = 8) -> dict:
    engine = engine or create_engine(get_settings().database_url, pool_pre_ping=True)
    golden_path = REPO_ROOT / "eval" / "golden_f1.jsonl"
    if not golden_path.exists():
        return {"error": "golden set missing (run the generator first)"}
    golden = [
        json.loads(line)
        for line in golden_path.read_text(encoding="utf-8").splitlines()
        if line.strip()
    ]
    answerable = [g for g in golden if g["answerable"]]
    hits = 0
    items: list[dict] = []
    for g in answerable:
        chunks = retrieve(g["question"], engine, get_embedding_provider(), top_k=top_k)
        hit = any(
            c.doc_id == g["expected_doc"] and c.clause_no == g["expected_clause_no"] for c in chunks
        )
        hits += 1 if hit else 0
        items.append({"q_id": g["q_id"], "hit": hit})

    def _select_active() -> Any:
        from hr_assistant.platform.db.models import Document

        return select(Document).where(Document.status == "active")

    with Session(engine) as s:
        active = [f"{d.doc_id}@{d.version}" for d in s.execute(_select_active()).scalars().all()]
    return {
        "hit_rate": hits / len(answerable) if answerable else 0.0,
        "target": 1.0,
        "top_k": top_k,
        "items": items,
        "active_versions": active,
        "env": get_settings().environment,
    }
