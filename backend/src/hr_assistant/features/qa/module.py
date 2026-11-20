"""QA FeatureModule registration (PLATFORM-STANDARDS §2.1)."""

from __future__ import annotations

from fastapi import APIRouter

from hr_assistant.platform.registry import FeatureModule

MODULE = FeatureModule(
    name="qa",
    version="1.0.0",
    router=lambda: _router(),
    permissions=("chat",),
)


def _router() -> APIRouter:
    # Imported here so the module import stays cheap and side-effect free.
    from hr_assistant.features.qa.api import router

    return router
