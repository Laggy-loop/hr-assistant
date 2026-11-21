"""Alerts (F2) FeatureModule registration — populated in M4 (flag default OFF
until the engine lands)."""

from __future__ import annotations

from typing import Any

from fastapi import APIRouter

from hr_assistant.platform.registry import FeatureModule


def _router() -> APIRouter:
    from hr_assistant.features.alerts.api import router

    return router


MODULE = FeatureModule(
    name="alerts",
    version="0.2.0",
    router=lambda: _router(),
    permissions=("view_alerts", "give_alert_feedback"),
    graphs=lambda: {
        # lazy factories: the graph is compiled only when actually used
        "alert": build_alert_graph_factory,
        "checkin": build_checkin_graph_factory,
    },
)


def build_alert_graph_factory() -> Any:
    from hr_assistant.features.alerts.graph import build_alert_graph
    from hr_assistant.platform.db.session import get_engine
    from hr_assistant.platform.llm.adapter import get_llm_adapter

    return build_alert_graph(get_engine(), get_llm_adapter())


def build_checkin_graph_factory() -> Any:
    from hr_assistant.features.alerts.graph import build_checkin_graph
    from hr_assistant.platform.db.session import get_engine

    return build_checkin_graph(get_engine())
