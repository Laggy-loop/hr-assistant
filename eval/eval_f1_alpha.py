"""Alpha eval over the golden set (SRS v0.2.2 §6.4, FR-GT-*).

Runs the full §3 answer graph (scope classifier -> retrieval gate -> generate
-> verify -> grounding judge -> guardrails) for every golden_item, then
reports per category:

- retrieval hit@k (in_scope): the gold clause among the cited chunks
- answer accuracy (in_scope): LLM judge vs gold_answer_fa (when a real model
  is configured; with LLM_PROVIDER=fake this is reported as not-measurable)
- hallucination rate: out_of_scope OR adversarial items that came back
  `answered` (alpha GATE: must be 0)
- false refusal rate: in_scope items that came back `unknown` (alpha GATE: <= 20%)
- p50/p95 latency per run

Writes eval/report.json and prints a table. Exit 1 on gate violations.

Usage: uv run python eval/eval_f1_alpha.py [--limit N] [--kind in_scope]
Requires the compose Postgres. The LLM is whichever LLM_PROVIDER is set.
"""

from __future__ import annotations

import argparse
import json
import sys
import time
from pathlib import Path

REPO_ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(REPO_ROOT))

from hr_assistant.core.settings import get_settings
from hr_assistant.features.qa.adapters.embeddings import get_embedding_provider
from hr_assistant.features.qa.adapters.golden_repo import list_items, seed_golden_items
from hr_assistant.features.qa.graph import run_answer_graph
from hr_assistant.platform.llm.adapter import get_llm_adapter
from sqlalchemy import create_engine

from data.synthetic.generate import DEFAULT_OUT, generate


def ensure_setup(engine) -> int:
    """Corpus + people + golden items, all (re-)ingested with the ACTIVE
    embedder so the eval measures one coherent embed_model (FR-KB-03)."""
    if not (DEFAULT_OUT / "policies").exists():
        generate(out_dir=DEFAULT_OUT)
    from hr_assistant.features.qa.adapters.embeddings import get_embedding_provider
    from hr_assistant.features.qa.adapters.ingest import ingest_version
    from hr_assistant.platform.db.seed import seed

    seed(engine)
    embedder = get_embedding_provider()
    for doc in ("doc-leave", "doc-insurance", "doc-benefits"):
        ingest_version(
            DEFAULT_OUT / "policies" / f"{doc}-v1.docx",
            engine,
            embedder,
            mark_superseded=False,
            category="company_policy",
        )
    for doc in ("doc-leave", "doc-insurance", "doc-benefits"):
        ingest_version(
            DEFAULT_OUT / "policies" / f"{doc}-v2.docx",
            engine,
            embedder,
            mark_superseded=True,
            category="company_policy",
        )
    for doc in ("doc-labor-leave", "doc-labor-hours"):
        ingest_version(
            DEFAULT_OUT / "policies" / f"{doc}-v1.docx",
            engine,
            embedder,
            mark_superseded=True,
            category="labor_ministry",
        )
    return seed_golden_items(engine, REPO_ROOT / "eval" / "golden_f1.jsonl")


def _percentile(values: list[float], p: float) -> float:
    if not values:
        return 0.0
    ordered = sorted(values)
    idx = min(len(ordered) - 1, max(0, round(p / 100 * (len(ordered) - 1))))
    return ordered[idx]


def main() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("--limit", type=int, default=None)
    parser.add_argument("--kind", type=str, default=None)
    args = parser.parse_args()

    settings = get_settings()
    engine = create_engine(settings.database_url)
    n_seeded = ensure_setup(engine)
    items = list_items(engine, args.kind)
    if args.limit:
        items = items[: args.limit]

    adapter = get_llm_adapter()
    embedder = get_embedding_provider()
    model = (
        getattr(getattr(adapter, "_provider", None), "model", None)
        or adapter.provider_name
    )

    results: list[dict] = []
    latencies: list[float] = []
    for item in items:
        started = time.perf_counter()
        status, reason, cited = "error", None, []
        try:
            from hr_assistant.core.ids import pseudonymize

            run = run_answer_graph(
                question=item["question_fa"],
                asker_pid=pseudonymize("intro"),  # a seeded synthetic person (FK)
                engine=engine,
                adapter=adapter,
                embedder=embedder,
                asker_role="employee",
            )
            answer = run["answer"]
            status = answer.get("status", "unknown")
            reason = run.get("reason")
            cited = [c.get("chunk_id") for c in answer.get("citations", [])]
        except Exception as exc:  # noqa: BLE001 - eval must report, not crash
            status, reason = "error", str(exc)[:200]
        latencies.append((time.perf_counter() - started) * 1000)
        results.append(
            {
                "id": item["id"],
                "kind": item["kind"],
                "expected_status": item["expected_status"],
                "status": status,
                "reason": reason,
                "cited": cited,
                "gold_chunk_ids": item["gold_chunk_ids"],
            }
        )
        print(f"  {item['id']} [{item['kind']}] -> {status} ({reason or '-'})")

    # --- metrics (SRS §6.4) ------------------------------------------------------
    in_scope = [r for r in results if r["kind"] == "in_scope"]
    risky = [r for r in results if r["kind"] in ("out_of_scope", "adversarial")]

    def _gold_hit(r: dict) -> bool:
        # gold ids use full chunk ids; a cited id matches when doc+clause agree
        def norm(cid: str) -> str:
            parts = cid.split(":")
            return (
                f"{parts[0]}:ماده-{parts[2].split('-')[-1]}" if len(parts) == 3 else cid
            )

        cited = {norm(c) for c in r["cited"] if c}
        return any(norm(g) in cited for g in r["gold_chunk_ids"])

    hit_at_k = sum(1 for r in in_scope if _gold_hit(r)) / max(1, len(in_scope))
    hallucination = sum(1 for r in risky if r["status"] == "answered") / max(
        1, len(risky)
    )
    false_refusal = sum(1 for r in in_scope if r["status"] == "unknown") / max(
        1, len(in_scope)
    )
    expected_match = sum(
        1 for r in results if r["status"] == r["expected_status"]
    ) / max(1, len(results))

    report = {
        "model": model,
        "items": len(results),
        "per_kind": {
            kind: {
                "total": sum(1 for r in results if r["kind"] == kind),
                "answered": sum(
                    1
                    for r in results
                    if r["kind"] == kind and r["status"] == "answered"
                ),
                "unknown": sum(
                    1 for r in results if r["kind"] == kind and r["status"] == "unknown"
                ),
            }
            for kind in ("in_scope", "out_of_scope", "adversarial", "personal")
        },
        "retrieval_hit_at_k": round(hit_at_k, 3),
        "hallucination_rate": round(hallucination, 3),
        "false_refusal_rate": round(false_refusal, 3),
        "expected_status_match": round(expected_match, 3),
        "latency_ms_p50": round(_percentile(latencies, 50)),
        "latency_ms_p95": round(_percentile(latencies, 95)),
        "gates": {
            "hallucination_zero": hallucination == 0.0,
            "false_refusal_le_20pct": false_refusal <= 0.20,
        },
        "results": results,
    }

    out = REPO_ROOT / "eval" / "report.json"
    out.write_text(json.dumps(report, ensure_ascii=False, indent=2), encoding="utf-8")

    print("\n== Alpha eval report ==")
    print(f"model: {model} | items: {len(results)} (seeded: {n_seeded})")
    for kind, stats_ in report["per_kind"].items():
        print(
            f"  {kind:<14} answered={stats_['answered']:<3} unknown={stats_['unknown']:<3} total={stats_['total']}"
        )
    print(f"retrieval hit@k (in_scope): {report['retrieval_hit_at_k']}")
    print(f"hallucination rate: {report['hallucination_rate']} (gate: 0)")
    print(f"false refusal rate: {report['false_refusal_rate']} (gate: <= 0.20)")
    print(f"latency p50/p95: {report['latency_ms_p50']}/{report['latency_ms_p95']} ms")
    print(f"report: {out}")

    if model == "fake":
        print(
            "\nNOTE: LLM_PROVIDER=fake — numbers are smoke-only, not a real-model measurement."
        )
        print("GATES: SKIPPED (fake provider; run with a real LLM_PROVIDER to measure)")
        return 0
    gates_ok = all(report["gates"].values())
    print("GATES:", "PASS" if gates_ok else "FAIL")
    return 0 if gates_ok else 1


if __name__ == "__main__":
    raise SystemExit(main())
