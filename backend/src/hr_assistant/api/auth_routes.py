"""Auth routes (demo): POST /api/v1/auth/demo-login → JWT for a seeded role."""

from __future__ import annotations

from fastapi import APIRouter, Depends
from sqlalchemy.engine import Engine

from hr_assistant.api.deps import get_engine
from hr_assistant.platform.auth import AuthUser, LoginRequest, create_token, demo_login

router = APIRouter(prefix="/auth", tags=["auth"])


@router.post("/demo-login")
def demo_login_route(body: LoginRequest, engine: Engine = Depends(get_engine)) -> dict:
    user: AuthUser = demo_login(body.role, engine)
    return {"token": create_token(user), "pid": user.pid, "role": user.role}
