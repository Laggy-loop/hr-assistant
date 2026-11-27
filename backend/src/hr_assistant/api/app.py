"""App factory (PLATFORM-STANDARDS §2.1, §5.1).

- Mounts only features enabled in config/flags.yaml, under /api/v1.
- GET /api/v1/meta exposes {version, env, enabled_features} (frontend reads it).
- Dev routes (/dev/*) exist only when ENV ∈ dev|test|demo (AT-ENV-01).
- Domain errors map to problem-details responses in ONE place (§3/§4).
"""

from __future__ import annotations

import asyncio
from collections.abc import AsyncIterator
from contextlib import asynccontextmanager

from fastapi import FastAPI, Header, Request
from fastapi.responses import JSONResponse

from hr_assistant.core.errors import AppError
from hr_assistant.core.logging import configure_logging
from hr_assistant.core.settings import Settings, get_settings
from hr_assistant.features.registry import ALL_MODULES
from hr_assistant.platform.auth import AuthUser
from hr_assistant.platform.registry import load_flags

DEV_ALLOWED_ENVS = ("dev", "development", "test", "demo")

# FR-LIVE-04: how often the background loop re-probes the LLM (config override).
LLM_PROBE_INTERVAL_S_DEFAULT = 300


def _llm_health_field(llm_state: dict) -> str:
    """ok|degraded|down for GET /health (FR-LIVE-03)."""
    if llm_state.get("ok") is True:
        return "ok"
    if llm_state.get("ok") is None:
        return "degraded"  # not probed yet (e.g. first request before lifespan ran)
    return "down"


def create_app(settings: Settings | None = None) -> FastAPI:
    settings = settings or get_settings()
    configure_logging()

    # Shared, mutated by the startup probe and the background re-probe loop.
    llm_state: dict = {
        "ok": None,
        "model": None,
        "latency_ms": None,
        "checked_at": None,
        "error": "not probed yet",
    }

    def _run_probe() -> None:
        """Startup/re-probe: one tiny chat against the configured model (FR-LIVE-01).

        Never crashes the app; failures are logged and surfaced via /health.
        """
        import logging

        from hr_assistant.platform.llm.adapter import get_llm_adapter, probe_llm

        try:
            result = probe_llm(get_llm_adapter())
            llm_state.clear()
            llm_state.update(result)
            if not result["ok"]:
                logging.getLogger("hr_assistant.llm").error(
                    "llm probe failed", extra={"error": (result["error"] or "")[:200]}
                )
        except Exception as exc:  # noqa: BLE001 - failure must not crash the app
            llm_state.clear()
            llm_state.update({"ok": False, "error": str(exc)[:300]})

    @asynccontextmanager
    async def lifespan(app: FastAPI) -> AsyncIterator[None]:
        import logging

        from hr_assistant.platform.llm.adapter import get_llm_adapter

        # FR-LLM-12 / AT-LLM-02: build once at startup so an empty/unknown
        # LLM_PROVIDER fails here with an error that NAMES the variable —
        # not as a 500 on the first chat request. In the test env the
        # settings validator already resolved it to `fake`, so tests pass.
        try:
            app.state.llm_adapter = get_llm_adapter()
        except ValueError as exc:
            logging.getLogger("hr_assistant.llm").error("llm startup: %s", exc)
            if settings.environment not in ("test",):
                raise

        # FR-GRAPH-04: the PostgresSaver lives in the SAME database and is
        # created once per process; contract tests without a DB degrade to None.
        try:
            from hr_assistant.platform.graph_runtime import get_postgres_checkpointer

            app.state.checkpointer = get_postgres_checkpointer()
        except Exception:  # noqa: BLE001
            app.state.checkpointer = None

        _run_probe()

        async def _reprobe_loop() -> None:
            # FR-LIVE-04: background re-probe every N seconds (FR-LIVE-04).
            interval = LLM_PROBE_INTERVAL_S_DEFAULT
            try:
                from hr_assistant.core.settings import load_tunable

                interval = int(
                    (load_tunable("app.yaml").get("llm", {}) or {}).get(
                        "probe_interval_s", LLM_PROBE_INTERVAL_S_DEFAULT
                    )
                )
            except Exception:  # noqa: BLE001 - config is optional
                pass
            while True:
                await asyncio.sleep(interval)
                try:
                    _run_probe()
                except Exception:  # noqa: BLE001 - the loop must survive probes
                    pass

        task = asyncio.create_task(_reprobe_loop())
        yield
        task.cancel()

    app = FastAPI(
        title=settings.app_name,
        version=settings.version,
        docs_url="/docs",  # OpenAPI is the contract (§3); enabled in all prototype envs
        lifespan=lifespan,
    )
    app.state.llm_status = llm_state

    @app.exception_handler(AppError)
    async def app_error_handler(_: Request, exc: AppError) -> JSONResponse:
        return JSONResponse(status_code=exc.status, content=exc.to_problem())

    @app.get("/health", tags=["health"])
    def health() -> dict[str, str]:
        return {
            "status": "ok",
            "app": settings.app_name,
            "environment": settings.environment,
            "llm": _llm_health_field(llm_state),  # FR-LIVE-03
        }

    @app.get("/api/v1/health/llm", tags=["health"])
    def health_llm(
        probe: int = 0,
        authorization: str = Header(default=""),
    ) -> dict:
        """LLM status detail (FR-LIVE-02, UI status dot FR-LIVE-06).

        `probe=1` forces a fresh synchronous probe (AT-LIVE-01, make test-live).
        In `pilot` only HR sees the full detail (model id, latency, error);
        everyone else gets just the ok/degraded/down field. Other envs are open.
        """
        if probe:
            _run_probe()
        user: AuthUser | None = None
        if authorization.startswith("Bearer "):
            try:
                from hr_assistant.platform.auth import decode_token

                user = decode_token(authorization.removeprefix("Bearer ").strip())
            except Exception:  # noqa: BLE001 - a bad token still shows the status
                user = None
        if settings.environment == "pilot" and (user is None or user.role != "hr"):
            return {"llm": _llm_health_field(llm_state)}
        return {"llm": _llm_health_field(llm_state), **llm_state}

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
