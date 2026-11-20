"""Alerts (F2) FeatureModule registration — populated in M4 (flag default OFF
until the engine lands)."""

from __future__ import annotations

from fastapi import APIRouter

from hr_assistant.platform.registry import FeatureModule


def _router() -> APIRouter:
    from hr_assistant.features.alerts.api import router

    return router


MODULE = FeatureModule(
    name="alerts",
    version="0.1.0",
    router=lambda: _router(),
    permissions=("view_alerts", "give_alert_feedback"),
)
