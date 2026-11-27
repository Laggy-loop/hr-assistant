"""M6 graph tests (BUILD-SPEC §14 M6: "graph tests pass").

- answer_graph: answered + unknown paths over the compose DB (fake LLM, mock embeddings)
- alert_graph: tier-C pending_hr triggers a LangGraph interrupt; Command(resume)
  with an HR decision makes the alert visible (human-in-the-loop)
- checkin_graph: interrupt at the question; resume persists the manager's observation
- PostgresSaver smoke test: checkpoints live in the SAME database (BUILD-SPEC §7)
"""

from __future__ import annotations

import os
from pathlib import Path

import pytest
from sqlalchemy import create_engine, select
from sqlalchemy.orm import Session

os.environ.setdefault("EMBED_PROVIDER", "mock")
os.environ.setdefault("LLM_PROVIDER", "fake")
# test config: retrieval gate OFF (mock embeddings cannot be calibrated)
os.environ.setdefault(
    "CONFIG_DIR",
    str(Path(__file__).resolve().parents[3] / "config-test"),
)

from alembic import command as alembic_command  # noqa: E402
from alembic import config as alembic_config  # noqa: E402
from data.synthetic.generate import generate  # noqa: E402
from langgraph.types import Command  # noqa: E402

from hr_assistant.core.ids import pseudonymize  # noqa: E402
from hr_assistant.features.alerts.graph import build_alert_graph, build_checkin_graph  # noqa: E402
from hr_assistant.features.alerts.service import recompute_alerts  # noqa: E402
from hr_assistant.features.qa.graph import build_answer_graph, run_answer_graph  # noqa: E402
from hr_assistant.platform.db.models import Alert, Checkin  # noqa: E402
from hr_assistant.platform.db.seed import seed  # noqa: E402
from hr_assistant.platform.graph_runtime import make_memory_checkpointer  # noqa: E402
from hr_assistant.platform.llm.adapter import LLMAdapter  # noqa: E402

DB_URL = os.environ.get(
    "DATABASE_URL", "postgresql://hr_assistant:hr_assistant_dev@localhost:5432/hr_assistant"
)
ROOT = Path(__file__).parents[3]


def _db_reachable(url: str) -> bool:
    try:
        create_engine(url, connect_args={"connect_timeout": 3}).connect().close()
        return True
    except Exception:
        return False


DB_UP = _db_reachable(DB_URL)
pytestmark = pytest.mark.skipif(not DB_UP, reason="compose Postgres not reachable")


@pytest.fixture(scope="module")
def migrated_engine(tmp_path_factory):
    cfg = alembic_config.Config(str(ROOT / "backend" / "alembic.ini"))
    cfg.set_main_option("script_location", str(ROOT / "backend" / "migrations"))
    alembic_command.upgrade(cfg, "head")
    yield create_engine(DB_URL)


@pytest.fixture(scope="module")
def corpus(tmp_path_factory) -> Path:
    if Path("data/synthetic/generated/policies").exists():
        return Path("data/synthetic/generated")
    out = tmp_path_factory.mktemp("gen")
    generate(out_dir=out, golden_path=out / "golden_f1.jsonl")
    return out


@pytest.fixture(scope="module")
def prepared(migrated_engine, corpus) -> Path:
    seed(migrated_engine, corpus / "people.json")
    recompute_alerts(
        engine=migrated_engine,
        adapter=LLMAdapter(provider="fake"),
        generated_dir=corpus,
    )
    return corpus


# --- answer graph ----------------------------------------------------------------


def test_answer_graph_answered_path(migrated_engine, corpus) -> None:
    from datetime import UTC, datetime

    class _Clock:
        def now(self):
            return datetime.now(UTC)

    graph = build_answer_graph(
        engine=migrated_engine,
        adapter=LLMAdapter(provider_instance=_EchoAnswerProvider(mode="echo")),
        embedder=_MockEmbedder(),
        clock=_Clock(),
        checkpointer=make_memory_checkpointer(),
    )
    result = graph.invoke(
        {
            "question": "سهمیه مرخصی استحقاقی سالانه چند روز است؟",
            "asker_pid": pseudonymize("intro"),
        },
        {"configurable": {"thread_id": "qa-test-answered"}},
    )
    answer = result["answer"]
    assert answer["status"] == "answered"
    assert answer["citations"] and answer["citations"][0]["doc_id"] == "doc-leave"


def test_answer_graph_unknown_path(migrated_engine, corpus) -> None:
    graph = build_answer_graph(
        engine=migrated_engine,
        adapter=LLMAdapter(provider_instance=_EchoAnswerProvider(mode="unknown")),
        embedder=_MockEmbedder(),
        checkpointer=make_memory_checkpointer(),
    )
    result = graph.invoke(
        {
            "question": "سیاست دورکاری چند روز در هفته است؟",
            "asker_pid": pseudonymize("intro"),
        },
        {"configurable": {"thread_id": "qa-test-unknown"}},
    )
    assert result["answer"]["status"] == "unknown"
    assert result["answer"]["escalation_id"]


# --- alert graph: interrupt for tier C, resume approves ---------------------------


def test_alert_graph_interrupts_and_resumes(migrated_engine, prepared) -> None:
    engine = migrated_engine
    # other test modules may have approved the tier-C alert already; restore it
    # to pending so this test exercises the interrupt deterministically
    with Session(engine) as s:
        for a in s.execute(select(Alert).where(Alert.tier == "C")).scalars().all():
            a.status = "pending_hr"
        s.commit()
    graph = build_alert_graph(
        engine, LLMAdapter(provider="fake"), checkpointer=make_memory_checkpointer()
    )
    thread = {"configurable": {"thread_id": "alert-graph-test-1"}}

    result = graph.invoke({}, thread)
    interrupts = result.get("__interrupt__", [])
    assert interrupts, "tier-C pending alerts must interrupt for HR review"
    payload = interrupts[0].value
    assert payload["pending_alerts"]

    # resume with an HR approval decision for the pending tier-C alert
    with Session(engine) as s:
        pending = s.execute(select(Alert).where(Alert.status == "pending_hr")).scalars().all()
        assert pending, "fixture must have a pending tier-C alert"
    # the compute node already ran inside the failed invoke and persisted alerts
    # (checkpointer replays it on resume) — resume the review node:
    result = graph.invoke(
        Command(resume={"approve": [p.alert_id for p in pending], "by_pid": pseudonymize("hr")}),
        thread,
    )
    approved = result["approved"]
    assert approved and all(a["status"] == "visible" for a in approved)
    with Session(engine) as s:
        for a in s.execute(select(Alert)).scalars().all():
            if a.tier == "C":
                assert a.status == "visible"


def test_postgres_checkpointer_same_db(migrated_engine) -> None:
    """BUILD-SPEC §7: checkpoints live in the same database as product tables."""
    from langgraph.checkpoint.postgres import PostgresSaver

    with PostgresSaver.from_conn_string(DB_URL) as checkpointer:
        checkpointer.setup()
        graph = build_answer_graph(
            engine=migrated_engine,
            adapter=LLMAdapter(provider_instance=_EchoAnswerProvider(mode="unknown")),
            embedder=_MockEmbedder(),
            checkpointer=checkpointer,
        )
        result = graph.invoke(
            {
                "question": "سیاست دورکاری چند روز در هفته است؟",
                "asker_pid": pseudonymize("intro"),
            },
            {"configurable": {"thread_id": "pg-saver-smoke"}},
        )
        assert result["answer"]["status"] == "unknown"
        checkpoints = checkpointer.list({"configurable": {"thread_id": "pg-saver-smoke"}})
        assert any(True for _ in checkpoints)


# --- checkin graph -----------------------------------------------------------------


def test_checkin_graph_interrupt_and_persist(migrated_engine) -> None:
    # idempotent across runs: clear prior rows for this member/week pair
    with Session(migrated_engine) as s:
        for old in (
            s.execute(
                select(Checkin).where(
                    Checkin.pid == pseudonymize("intro"), Checkin.week == "2026-W46"
                )
            )
            .scalars()
            .all()
        ):
            s.delete(old)
        s.commit()
    graph = build_checkin_graph(migrated_engine, checkpointer=make_memory_checkpointer())
    thread = {"configurable": {"thread_id": "checkin-test-1"}}
    mgr_pid = pseudonymize("mgr")
    member_pid = pseudonymize("intro")

    result = graph.invoke(
        {
            "manager_pid": mgr_pid,
            "pid": member_pid,
            "week": "2026-W46",
            "person_name": "سارا محمودی",
        },
        thread,
    )
    interrupts = result.get("__interrupt__", [])
    assert interrupts, "checkin must pause for the manager's response"
    assert "question_fa" in interrupts[0].value

    result = graph.invoke(
        Command(resume={"observation": "positive", "note": "انرژی خوبی داشت"}),
        thread,
    )
    assert result["response"]["observation"] == "positive"
    with Session(migrated_engine) as s:
        rows = (
            s.execute(select(Checkin).where(Checkin.pid == member_pid, Checkin.week == "2026-W46"))
            .scalars()
            .all()
        )
        assert len(rows) == 1 and rows[0].observation == "positive"


# --- helpers ------------------------------------------------------------------------


class _EchoAnswerProvider:
    """Same double as test_f1_answer: cites the first context chunk (echo) or
    reports unknown."""

    def __init__(self, mode: str = "echo") -> None:
        self.mode = mode

    def chat(self, messages, schema=None):  # noqa: ANN001, ANN202
        import json
        import re

        ctx = messages[-1]["content"]
        if self.mode == "unknown":
            return json.dumps(
                {"status": "unknown", "text_fa": "نمی‌دانم", "cited_chunk_ids": []},
                ensure_ascii=False,
            )
        m = re.search(r"\[([^\]]+)\] \(doc: [^\n]*\n(.*?)(?=\n\n\[|\Z)", ctx, re.S)
        if not m:
            return json.dumps({"status": "unknown", "text_fa": "نمی‌دانم", "cited_chunk_ids": []})
        cid, clause_text = m.group(1), m.group(2).strip()
        return json.dumps(
            {"status": "answered", "text_fa": clause_text, "cited_chunk_ids": [cid]},
            ensure_ascii=False,
        )

    def embed(self, texts):  # noqa: ANN001, ANN202
        raise NotImplementedError


class _MockEmbedder:
    dim = 1024

    def embed_passages(self, texts):
        from hr_assistant.features.qa.adapters.embeddings import MockEmbedding

        return MockEmbedding().embed_passages(texts)

    def embed_query(self, text):
        from hr_assistant.features.qa.adapters.embeddings import MockEmbedding

        return MockEmbedding().embed_query(text)


# --- SRS v0.2.2 AT-GRAPH-01/02: trace recorded, llm_error propagated --------------


def test_at_graph_01_trace_recorded_and_persisted(migrated_engine) -> None:
    """AT-GRAPH-01: /qa/chat path executes the fixed node order; the trace is
    returned and persisted to question.trace (FR-GRAPH-06)."""
    from sqlalchemy.orm import Session as _Session

    from hr_assistant.platform.db.models import Question as _Question

    conv = "conv-at-graph-01"
    result = run_answer_graph(
        question="سهمیه مرخصی استحقاقی سالانه چند روز است؟",
        asker_pid=pseudonymize("intro"),
        engine=migrated_engine,
        adapter=LLMAdapter(provider_instance=_EchoAnswerProvider(mode="echo")),
        embedder=_MockEmbedder(),
        conversation_id=conv,
    )
    nodes = [t["node"] for t in result["trace"]]
    # fixed §3 order for the policy/answered path (FR-GRAPH-02)
    assert nodes == [
        "guard_input",
        "route",
        "retrieve",
        "gate_retrieval",
        "generate",
        "verify",
        "grounding_check",
        "guard_output",
        "respond",
    ]
    assert all(set(t) == {"node", "ms", "outcome"} for t in result["trace"])
    assert result["conversation_id"] == conv and result["q_id"]
    with _Session(migrated_engine) as s:
        row = s.get(_Question, result["q_id"])
        assert row is not None and row.trace
        assert [t["node"] for t in row.trace] == nodes
        assert row.conversation_id == conv


def test_at_graph_02_llm_timeout_maps_to_504_and_persists_reason(migrated_engine) -> None:
    """AT-GRAPH-02 (D3/D5): LLMTimeout in generate -> typed 504 raised, question
    saved with escalation reason llm_error — never shown as «نمی‌دانم»."""
    from sqlalchemy.orm import Session as _Session

    from hr_assistant.platform.db.models import Escalation as _Escalation
    from hr_assistant.platform.db.models import Question as _Question
    from hr_assistant.platform.llm.errors import LLMTimeout

    class _TimeoutProvider:
        def chat(self, messages, schema=None):  # noqa: ANN001, ANN202
            raise LLMTimeout("LLM_TIMEOUT_S exceeded")

        def embed(self, texts):  # noqa: ANN001, ANN202
            raise NotImplementedError

    with pytest.raises(LLMTimeout):
        run_answer_graph(
            question="مدت دوره آزمایشی چقدر است؟",
            asker_pid=pseudonymize("intro"),
            engine=migrated_engine,
            adapter=LLMAdapter(provider_instance=_TimeoutProvider()),
            embedder=_MockEmbedder(),
        )
    with _Session(migrated_engine) as s:
        esc = (
            s.execute(
                select(_Escalation)
                .where(_Escalation.reason == "llm_error")
                .order_by(_Escalation.created_at.desc())
                .limit(1)
            )
            .scalars()
            .first()
        )
        assert esc is not None
        q = s.get(_Question, esc.q_id)
        assert q is not None
        trace_nodes = [t["node"] for t in (q.trace or [])]
        assert trace_nodes[-1] == "llm_error"
