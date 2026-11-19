"""Health endpoint — the only route in M0. Real routes arrive in M3-M5."""

from fastapi import APIRouter

from backend.api.settings import get_settings

router = APIRouter(tags=["health"])


@router.get("/health")
def health() -> dict[str, str]:
    settings = get_settings()
    return {"status": "ok", "app": settings.app_name, "environment": settings.environment}
