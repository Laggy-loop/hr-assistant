"""F1 retrieval eval — AT-F1-01 (BUILD-SPEC M2).

Runs the full retrieval pipeline over eval/golden_f1.jsonl against the
synthetic policy corpus:
  phase v1: ingest all three documents (v1) -> eval
  phase v2: ingest the v2 uploads (marks v1 superseded) -> eval (retrieval
            side of AT-F1-04: active version must be used)

Answerable golden items: gold (doc, clause_no) must appear in the top-k
(k and target hit-rate from config/retrieval.yaml `eval` — DEMO_DEFAULT).
Unanswerable items are reported informationally (the unknown/escalation
behavior itself is M3's AT-F1-05).

Exit code 1 if either phase's hit rate is below target.

Usage: uv run python eval/eval_f1_retrieval.py [--skip-v1-phase]
Requires the compose Postgres (scripts/eval.sh checks) — migrations are
applied automatically.
"""

from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path

REPO_ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(REPO_ROOT))

from alembic import command as alembic_command
from alembic import config as alembic_config
from hr_assistant.core.settings import get_settings
from hr_assistant.features.qa.adapters.embeddings import get_embedding_provider
from hr_assistant.features.qa.adapters.ingest import ingest_version
from hr_assistant.features.qa.adapters.retrieve import retrieve
from hr_assistant.platform.db.models import Document
from sqlalchemy import create_engine

from data.synthetic.generate import DEFAULT_OUT, generate


def ensure_corpus() -> Path:
    if not (DEFAULT_OUT / "policies").exists():
        generate(out_dir=DEFAULT_OUT)
    return DEFAULT_OUT


def ensure_migrations() -> None:
    import os

    os.environ.setdefault("DATABASE_URL", get_settings().database_url)
    cfg = alembic_config.Config(REPO_ROOT / "alembic.ini")
    cfg.set_main_option("script_location", str(REPO_ROOT / "backend" / "alembic"))
    alembic_command.upgrade(cfg, "head")


def load_golden() -> list[dict]:
    path = REPO_ROOT / "eval" / "golden_f1.jsonl"
    return [
        json.loads(line)
        for line in path.read_text(encoding="utf-8").splitlines()
        if line.strip()
    ]


def eval_phase(engine, golden: list[dict], top_k: int) -> dict:
    answerable = [g for g in golden if g["answerable"]]
    hits: list[dict] = []
    for item in answerable:
        chunks = retrieve(
            item["question"], engine, get_embedding_provider(), top_k=top_k
        )
        hit = any(
            c.doc_id == item["expected_doc"]
            and c.clause_no == item["expected_clause_no"]
            for c in chunks
        )
        hits.append(
            {
                "q_id": item["q_id"],
                "hit": hit,
                "top_chunk": chunks[0].chunk_id if chunks else None,
            }
        )
    # informational: unanswerable questions' max fused score (unknown-signal raw material for M3)
    unanswerable_scores = []
    for item in (g for g in golden if not g["answerable"]):
        chunks = retrieve(
            item["question"], engine, get_embedding_provider(), top_k=top_k
        )
        unanswerable_scores.append(
            {
                "q_id": item["q_id"],
                "max_rrf": max((c.rrf_score for c in chunks), default=0.0),
            }
        )
    hit_rate = sum(1 for h in hits if h["hit"]) / len(hits) if hits else 0.0
    return {"hit_rate": hit_rate, "items": hits, "unanswerable": unanswerable_scores}


def main() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument(
        "--skip-v1-phase",
        action="store_true",
        help="skip the v1 phase (corpus already migrated to v2)",
    )
    parser.add_argument("--top-k", type=int, default=None)
    args = parser.parse_args()

    import yaml

    rcfg = yaml.safe_load(
        (REPO_ROOT / "config" / "retrieval.yaml").read_text(encoding="utf-8")
    )
    eval_cfg = rcfg.get("eval", {})
    top_k = args.top_k or int(eval_cfg.get("top_k", 8))
    target = float(eval_cfg.get("target_hit_rate", 1.0))

    corpus = ensure_corpus()
    ensure_migrations()
    engine = create_engine(get_settings().database_url)
    golden = load_golden()

    results: dict[str, dict] = {}

    if not args.skip_v1_phase:
        for doc in ("doc-leave", "doc-insurance", "doc-benefits"):
            ingest_version(
                corpus / "policies" / f"{doc}-v1.docx",
                engine,
                get_embedding_provider(),
                mark_superseded=False,
            )
        results["v1"] = eval_phase(engine, golden, top_k)

    for doc in ("doc-leave", "doc-insurance", "doc-benefits"):
        ingest_version(
            corpus / "policies" / f"{doc}-v2.docx",
            engine,
            get_embedding_provider(),
            mark_superseded=True,
        )
    results["v2"] = eval_phase(engine, golden, top_k)

    # sanity: v2 is the only active set now
    from sqlalchemy.orm import Session

    with Session(engine) as s:
        active = [
            f"{d.doc_id}@{d.version}"
            for d in s.query(Document).filter_by(status="active")
        ]
        superseded = [
            f"{d.doc_id}@{d.version}"
            for d in s.query(Document).filter_by(status="superseded")
        ]

    report = {
        "target_hit_rate": target,
        "top_k": top_k,
        "results": results,
        "active_versions": active,
        "superseded_versions": superseded,
    }
    print(json.dumps(report, ensure_ascii=False, indent=2))

    phases = results.get("v2") or {}
    v1_phase = results.get("v1")
    ok = phases.get("hit_rate", 0.0) >= target
    if v1_phase is not None:
        ok = ok and v1_phase.get("hit_rate", 0.0) >= target
    print(
        f"VERDICT: {'PASS' if ok else 'FAIL'} (v1={v1_phase['hit_rate'] if v1_phase else 'skipped'}, "
        f"v2={phases.get('hit_rate')})"
    )
    return 0 if ok else 1


if __name__ == "__main__":
    raise SystemExit(main())
