"""API schemas skeleton for a new feature (kept separate from ORM/domain)."""

from __future__ import annotations

from pydantic import BaseModel


class ExampleResponse(BaseModel):
    status: str
