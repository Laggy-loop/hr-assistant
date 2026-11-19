"""FastAPI application factory for the HR assistant prototype.

M0 scope: minimal app with a health endpoint. F1/F2 logic arrives in M2-M4.
"""

from fastapi import FastAPI

from backend.api.routes import chat, health
from backend.api.settings import get_settings


def create_app() -> FastAPI:
    """Build the FastAPI app. Kept as a factory so tests can build isolated instances."""
    settings = get_settings()
    app = FastAPI(
        title=settings.app_name,
        version=settings.version,
        # Docs stay enabled for the prototype; the OpenAPI schema is the ERP integration contract.
        docs_url="/docs",
    )
    app.include_router(health.router)
    app.include_router(chat.router)
    return app


app = create_app()
