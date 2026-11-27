"""QA FeatureModule registration (PLATFORM-STANDARDS §2.1)."""

from __future__ import annotations

from typing import Any

from fastapi import APIRouter

from hr_assistant.features.qa.graph import build_answer_graph
from hr_assistant.platform.registry import FeatureModule

MODULE = FeatureModule(
    name="qa",
    version="1.0.0",
    router=lambda: _router(),
    permissions=("chat",),
    graphs=lambda: {
        # lazy factories: the graph is compiled only when actually used
        "answer": build_answer_graph_factory,
    },
)


def build_answer_graph_factory() -> Any:
    from hr_assistant.features.qa.adapters.embeddings import get_embedding_provider
    from hr_assistant.platform.db.session import get_engine
    from hr_assistant.platform.graph_runtime import get_postgres_checkpointer
    from hr_assistant.platform.llm.adapter import get_llm_adapter

    try:
        checkpointer = get_postgres_checkpointer()
    except Exception:  # noqa: BLE001 - no DB: run without resumability
        checkpointer = None
    return build_answer_graph(
        get_engine(), get_llm_adapter(), get_embedding_provider(), checkpointer=checkpointer
    )


def _router() -> APIRouter:
    # Imported here so the module import stays cheap and side-effect free.
    from hr_assistant.features.qa.api import router

    return router
