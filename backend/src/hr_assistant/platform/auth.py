"""JWT demo authentication + RBAC (BUILD-SPEC §2, FR-13; PLATFORM-STANDARDS §1).

Demo scope: POST /auth/demo-login issues a JWT for a seeded demo user (one per
role) with NO password — the prototype's documented auth mode. Real SSO is TBD
(QUESTIONS.md). Roles: employee | manager | hr | ceo.

RBAC rules implemented here (§2 matrix):
- employee: chat, notice, own data categories — NEVER alerts (not even their own);
- manager: alerts for OWN TEAM only, feedback on their team's alerts;
- hr: everything alert-related, uploads, unanswered questions, approvals;
- ceo: all alerts read-only; feedback is TBD (QUESTIONS.md Q7) → denied until decided.
"""

from __future__ import annotations

from datetime import UTC, datetime, timedelta
from typing import Any, Literal

import jwt
from fastapi import Depends, Header, HTTPException
from pydantic import BaseModel
from sqlalchemy import select
from sqlalchemy.engine import Engine
from sqlalchemy.orm import Session

from hr_assistant.core.errors import ForbiddenError
from hr_assistant.core.settings import get_settings
from hr_assistant.platform.db.models import Person

Role = Literal["employee", "manager", "hr", "ceo"]
TOKEN_ALGORITHM = "HS256"
TOKEN_TTL_HOURS = 12

ROLES: tuple[Role, ...] = ("employee", "manager", "hr", "ceo")

# Demo user per role = the synthetic fixture people (generator seeds them).
DEMO_USERS: dict[Role, str] = {
    "employee": "intro",
    "manager": "mgr",
    "hr": "hr",
    "ceo": "ceo",
}


class AuthUser(BaseModel):
    pid: str
    role: Role

    model_config = {"frozen": True}


class LoginRequest(BaseModel):
    role: Role


def _jwt_secret() -> str:
    secret = getattr(get_settings(), "jwt_secret", "")
    if not secret:
        # Dev default keeps the demo runnable; MUST be overridden outside local dev.
        secret = "dev-only-jwt-secret-not-for-deployment"
    return secret


def create_token(user: AuthUser) -> str:
    payload = {
        "pid": user.pid,
        "role": user.role,
        "exp": datetime.now(UTC) + timedelta(hours=TOKEN_TTL_HOURS),
    }
    return jwt.encode(payload, _jwt_secret(), algorithm=TOKEN_ALGORITHM)


def decode_token(token: str) -> AuthUser:
    try:
        payload = jwt.decode(token, _jwt_secret(), algorithms=[TOKEN_ALGORITHM])
    except jwt.PyJWTError as exc:
        raise HTTPException(
            status_code=401, detail={"title": "invalid token", "detail": str(exc)}
        ) from exc
    role = payload.get("role")
    if role not in ROLES:
        raise HTTPException(status_code=401, detail={"title": "invalid role in token"})
    return AuthUser(pid=payload["pid"], role=role)


def demo_login(role: Role, engine: Engine) -> AuthUser:
    """Resolve the demo user for a role from the person table (seeded)."""
    internal = DEMO_USERS[role]
    from hr_assistant.core.ids import pseudonymize

    pid = pseudonymize(internal)
    with Session(engine) as s:
        person = s.execute(select(Person).where(Person.pid == pid)).scalar_one_or_none()
    if person is None or person.role != role:
        # seed() has not run, or the fixture changed — fail clearly.
        raise HTTPException(
            status_code=503,
            detail={"title": "demo users missing", "detail": "run POST /dev/seed first"},
        )
    return AuthUser(pid=pid, role=role)


def get_current_user(token: str) -> AuthUser:
    """Decode a bearer token into an AuthUser."""
    return decode_token(token)


def require_role(*allowed: Role) -> Any:
    """Dependency factory: 403 unless the caller's role is allowed (FR-13)."""

    def dependency(user: AuthUser) -> AuthUser:
        if user.role not in allowed:
            raise ForbiddenError(f"role {user.role!r} may not access this resource")
        return user

    return dependency


def manager_team_pids(engine: Engine, manager_pid: str) -> set[str]:
    """pids of the manager's direct team (RBAC scoping for managers)."""
    with Session(engine) as s:
        rows = s.execute(select(Person.pid).where(Person.manager_pid == manager_pid)).all()
    return {row[0] for row in rows}


# --- FastAPI dependency wiring (kept here so FEATURE routers never import the
#     api composition layer — import-linter layered contract) ---


def _bearer_header(authorization: str = Header(default="")) -> str:
    if not authorization.startswith("Bearer "):
        from fastapi import HTTPException

        raise HTTPException(status_code=401, detail={"title": "missing bearer token"})
    return authorization.removeprefix("Bearer ").strip()


def get_auth_user(authorization: str = Depends(_bearer_header)) -> AuthUser:
    """FastAPI dependency: Authorization: Bearer <demo JWT>."""
    return decode_token(authorization)
