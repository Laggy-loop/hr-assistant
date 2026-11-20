"""GATE 1 demo — F1 end-to-end with the real configured LLM (BUILD-SPEC §14 M3).

Runs the four demo beats against the compose Postgres + real embeddings + the
provider from .env:

  1. policy question  -> cited answer (title, ماده, version, effective date)
  2. out-of-corpus    -> «نمی‌دانم» + question row (unknown) + escalation row
  3. version switch   -> same question before/after uploading v2 (AT-F1-04)
  4. personal data    -> labelled demo balance for formal staff; refusal +
                         named contact for informal staff (AT-F1-06)

Usage: uv run python eval/demo_f1.py
"""

from __future__ import annotations

import sys
from pathlib import Path

REPO_ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(REPO_ROOT))

from hr_assistant.core.ids import pseudonymize
from hr_assistant.core.settings import get_settings
from hr_assistant.features.qa.adapters.embeddings import get_embedding_provider
from hr_assistant.features.qa.adapters.ingest import ingest_version
from hr_assistant.features.qa.service import answer_question
from hr_assistant.platform.llm.adapter import LLMAdapter
from sqlalchemy import create_engine, text

CORPUS = REPO_ROOT / "data" / "synthetic" / "generated" / "policies"
FORMAL = pseudonymize("intro")  # demo employee (seeded)
INFORMAL = pseudonymize("inf")  # informal staff (seeded)
LEAVE_Q = "سهمیه مرخصی استحقاقی سالانه چند روز است؟"
OUT_Q = "سیاست دورکاری چند روز در هفته است؟"


def print_answer(title: str, ans) -> None:
    print(f"\n--- {title} ---")
    print(f"status     : {ans.status}")
    print(f"answer     : {ans.text_fa}")
    for c in ans.citations:
        print(
            f"citation   : {c.doc_title} | ماده {c.clause_no} | نسخه {c.version} | اعمال {c.effective_date}"
        )
    if ans.escalation_id:
        print(f"escalation : {ans.escalation_id}")


def ensure_state(engine) -> None:
    """Self-contained setup: migrations to head, demo people, corpus at v1."""
    import os

    from alembic import command as alembic_command
    from alembic import config as alembic_config

    os.environ.setdefault("DATABASE_URL", get_settings().database_url)
    cfg = alembic_config.Config(REPO_ROOT / "alembic.ini")
    cfg.set_main_option("script_location", str(REPO_ROOT / "backend" / "alembic"))
    alembic_command.upgrade(cfg, "head")

    from hr_assistant.platform.db.seed import seed

    seed(engine)
    print("state: migrations at head, demo people seeded")


def main() -> int:
    engine = create_engine(get_settings().database_url)
    embedder = get_embedding_provider()
    adapter = LLMAdapter()
    print(f"LLM provider: {adapter.provider_name}")
    ensure_state(engine)

    # -- reset to a clean "before" state: v1 active everywhere
    for doc in ("doc-leave", "doc-insurance", "doc-benefits"):
        ingest_version(
            CORPUS / f"{doc}-v1.docx", engine, embedder, mark_superseded=False
        )
    print("corpus: v1 ingested (active)")

    # 1. policy question
    print_answer(
        "1) policy question",
        answer_question(LEAVE_Q, FORMAL, engine, adapter, embedder),
    )

    # 2. out-of-corpus question -> unknown + escalation
    ans = answer_question(OUT_Q, FORMAL, engine, adapter, embedder)
    print_answer("2) out-of-corpus question", ans)
    if ans.escalation_id:
        with engine.connect() as c:
            row = c.execute(
                text("SELECT summary, status FROM escalation WHERE q_id = :q"),
                {"q": ans.escalation_id},
            ).first()
        print(f"   escalation row  : status={row[1]!r} | summary={row[0][:60]}…")
        print("   -> appears in the HR unanswered list (view arrives in M5)")

    # 3. version switch: upload v2, same question must answer from v2 (AT-F1-04)
    ingest_version(CORPUS / "doc-leave-v2.docx", engine, embedder, mark_superseded=True)
    print("\ncorpus: doc-leave v2 uploaded (v1 superseded)")
    print_answer(
        "3) same question after v2",
        answer_question(LEAVE_Q, FORMAL, engine, adapter, embedder),
    )

    # 4. personal data (FR-05)
    print_answer(
        "4a) personal — formal staff",
        answer_question("مرخصی‌ام چقدر مانده؟", FORMAL, engine, adapter, embedder),
    )
    print_answer(
        "4b) personal — informal staff",
        answer_question("مرخصی‌ام چقدر مانده؟", INFORMAL, engine, adapter, embedder),
    )

    print("\nGATE 1 demo complete.")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
