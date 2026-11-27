"""Graph runtime (PLATFORM-STANDARDS §1 platform layer): shared checkpointer.

LangGraph graphs ship WITH a checkpointer (skill rule 4) so interrupted runs
(tier-C HR approval, manager check-in) survive restarts and resume exactly
where they stopped. The PostgresSaver keeps checkpoints in the SAME database
as everything else (BUILD-SPEC §7).
"""

from __future__ import annotations

from typing import Any


def make_postgres_checkpointer() -> Any:
    """Long-lived Postgres checkpointer (call once per process).

    Creates the LangGraph checkpoint tables on first use (same DB as the
    product schema - BUILD-SPEC §7). For unit tests use
    langgraph.checkpoint.memory.MemorySaver instead.
    """
    from langgraph.checkpoint.postgres import PostgresSaver

    from hr_assistant.core.settings import get_settings

    saver_cm = PostgresSaver.from_conn_string(get_settings().database_url)
    saver = saver_cm.__enter__()
    saver.setup()
    return saver


def make_memory_checkpointer() -> Any:
    """In-memory checkpointer for tests."""
    from langgraph.checkpoint.memory import MemorySaver

    return MemorySaver()


_postgres_checkpointer: Any | None = None
_postgres_checkpointer_failed = False


def get_postgres_checkpointer() -> Any | None:
    """Process-wide PostgresSaver (FR-GRAPH-04: created once per process).

    Returns None when the database is unreachable (contract tests) — graphs
    still run, they just lose resumability. Call reset_postgres_checkpointer()
    in tests that switch databases.
    """
    global _postgres_checkpointer, _postgres_checkpointer_failed
    if _postgres_checkpointer is None and not _postgres_checkpointer_failed:
        try:
            _postgres_checkpointer = make_postgres_checkpointer()
        except Exception:  # noqa: BLE001 - no DB (contract tests): degrade, don't crash
            _postgres_checkpointer_failed = True
    return _postgres_checkpointer


def reset_postgres_checkpointer() -> None:
    global _postgres_checkpointer, _postgres_checkpointer_failed
    _postgres_checkpointer = None
    _postgres_checkpointer_failed = False
