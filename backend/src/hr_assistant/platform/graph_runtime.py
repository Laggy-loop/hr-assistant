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
