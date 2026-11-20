"""Feature skeleton (PLATFORM-STANDARDS §2.3): copy this folder, rename, add a
flag in config/flags.yaml (default OFF), register in features/registry.py."""

from __future__ import annotations

from fastapi import APIRouter

from hr_assistant.platform.registry import FeatureModule

router = APIRouter(tags=["_template"])


@router.get("/ping")
def ping() -> dict:
    return {"status": "ok"}


MODULE = FeatureModule(
    name="_template",
    version="0.1.0",
    router=lambda: router,
)
