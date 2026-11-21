"""App factory (PLATFORM-STANDARDS §2.1, §5.1).

- Mounts only features enabled in config/flags.yaml, under /api/v1.
- GET /api/v1/meta exposes {version, env, enabled_features} (frontend reads it).
- Dev routes (/dev/*) exist only when ENV ∈ dev|test|demo (AT-ENV-01).
- Domain errors map to problem-details responses in ONE place (§3/§4).
"""

from __future__ import annotations

from fastapi import FastAPI, Request
from fastapi.responses import JSONResponse

from hr_assistant.core.errors import AppError
from hr_assistant.core.logging import configure_logging
from hr_assistant.core.settings import Settings, get_settings
from hr_assistant.features.registry import ALL_MODULES
from hr_assistant.platform.registry import load_flags

DEV_ALLOWED_ENVS = ("dev", "test", "demo")


def create_app(settings: Settings | None = None) -> FastAPI:
    settings = settings or get_settings()
    configure_logging()
    app = FastAPI(
        title=settings.app_name,
        version=settings.version,
        docs_url="/docs",  # OpenAPI is the contract (§3); enabled in all prototype envs
    )

    @app.exception_handler(AppError)
    async def app_error_handler(_: Request, exc: AppError) -> JSONResponse:
        return JSONResponse(status_code=exc.status, content=exc.to_problem())

    @app.get("/health", tags=["health"])
    def health() -> dict[str, str]:
        return {"status": "ok", "app": settings.app_name, "environment": settings.environment}

    from hr_assistant.api.auth_routes import router as auth_router
    from hr_assistant.api.me_routes import router as me_router

    app.include_router(auth_router, prefix="/api/v1")
    app.include_router(me_router, prefix="/api/v1")

    @app.get("/api/v1/meta", tags=["meta"])
    def meta() -> dict:
        return {
            "version": settings.version,
            "env": settings.environment,
            "enabled_features": [m.name for m in ALL_MODULES if flags.get(m.name, False)],
        }

    # NOTE: meta is registered BEFORE feature routers only for readability —
    # everything lives on ONE app so the OpenAPI contract (§3) includes all
    # enabled-feature routes (a mounted sub-app would hide them from the schema).
    flags = load_flags(settings)
    for module in ALL_MODULES:
        if flags.get(module.name, False):
            app.include_router(module.router(), prefix=f"/api/v1/{module.name}")

    if settings.environment in DEV_ALLOWED_ENVS:
        from hr_assistant.api.dev_routes import router as dev_router

        app.include_router(dev_router)

    return app
