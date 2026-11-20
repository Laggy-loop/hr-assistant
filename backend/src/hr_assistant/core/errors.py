"""Domain exceptions and their problem-details mapping (PLATFORM-STANDARDS §3).

API errors use RFC-9457 problem details: {type, title, status, detail, code}.
Domain exceptions are raised in services and mapped to responses in ONE place
(api/app.py exception handlers); routers stay thin.
"""

from __future__ import annotations

from typing import Any


class AppError(Exception):
    """Base class for errors with a stable machine-readable code."""

    code = "app_error"
    title = "Application error"
    status = 500

    def __init__(self, detail: str = "") -> None:
        self.detail = detail or self.title
        super().__init__(self.detail)

    def to_problem(self) -> dict[str, Any]:
        return {
            "type": f"https://hr-assistant.local/errors/{self.code}",
            "title": self.title,
            "status": self.status,
            "detail": self.detail,
            "code": self.code,
        }


class NotFoundError(AppError):
    code = "not_found"
    title = "Not found"
    status = 404


class ForbiddenError(AppError):
    code = "forbidden"
    title = "Forbidden"
    status = 403


class ValidationError(AppError):
    code = "validation_error"
    title = "Validation error"
    status = 422


class LlmNotConfiguredError(AppError):
    code = "llm_not_configured"
    title = "LLM provider not configured"
    status = 503
