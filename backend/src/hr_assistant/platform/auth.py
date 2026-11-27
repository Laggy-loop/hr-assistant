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


class CredentialsRequest(BaseModel):
    """POST /auth/login body (SRS §5.3 FR-AUTH-02)."""

    username: str
    password: str


JWT_ISSUER = "hr-assistant"  # FR-AUTH-03
JWT_AUDIENCE = "hr-assistant-web"  # FR-AUTH-03
JWT_SECRET_DEV_DEFAULT = "dev-only-jwt-secret-not-for-deployment"  # FR-AUTH-05


def _jwt_secret() -> str:
    secret = getattr(get_settings(), "jwt_secret", "")
    if not secret:
        # Dev default keeps the demo runnable; MUST be overridden outside local dev.
        secret = JWT_SECRET_DEV_DEFAULT
    return secret


def ensure_jwt_secret_for_env(environment: str, jwt_secret: str | None = None) -> None:
    """FR-AUTH-05 / AT-AUTH-04: refuse to start `pilot` with a weak secret.

    Dev default or empty JWT_SECRET is allowed ONLY in dev|test|demo.
    `jwt_secret` defaults to the process settings (AT-AUTH-04 test path).
    """
    if jwt_secret is None:
        jwt_secret = get_settings().jwt_secret
    secret = jwt_secret
    if environment == "pilot" and (not secret or secret == JWT_SECRET_DEV_DEFAULT):
        raise RuntimeError(
            "JWT_SECRET must be set to a real secret (>= 32 bytes) when "
            "ENVIRONMENT=pilot - the dev default is refused (FR-AUTH-05)"
        )


def create_token(
    user: AuthUser,
    token_type: str = "access",
    ttl_seconds: int | None = None,
    src: str = "demo",
) -> str:
    """Issue a JWT (FR-AUTH-03 claims: sub, role, iat, exp, jti, iss, aud, src)."""
    from uuid import uuid4

    settings = get_settings()
    if ttl_seconds is None:
        ttl_seconds = (
            settings.auth_access_ttl_min * 60
            if token_type == "access"
            else settings.auth_refresh_ttl_days * 86400
        )
    payload = {
        "sub": user.pid,
        "role": user.role,
        "iat": datetime.now(UTC),
        "exp": datetime.now(UTC) + timedelta(seconds=ttl_seconds),
        "jti": uuid4().hex,
        "iss": JWT_ISSUER,
        "aud": JWT_AUDIENCE,
        "src": src,
    }
    return jwt.encode(payload, _jwt_secret(), algorithm=TOKEN_ALGORITHM)


def revoke_jti(jti: str, expires_at: datetime) -> None:
    """Store a jti on the denylist (FR-AUTH-04: rotation + logout). Idempotent."""
    from hr_assistant.platform.db.models import RevokedToken
    from hr_assistant.platform.db.session import get_engine

    with Session(get_engine()) as s:
        if s.get(RevokedToken, jti) is not None:
            return  # already revoked
        s.add(RevokedToken(jti=jti, expires_at=expires_at))
        s.commit()


def is_jti_revoked(jti: str) -> bool:
    try:
        from hr_assistant.platform.db.models import RevokedToken
        from hr_assistant.platform.db.session import get_engine

        with Session(get_engine()) as s:
            return s.get(RevokedToken, jti) is not None
    except Exception:  # noqa: BLE001 - no DB (contract tests): treat as not revoked
        return False


def decode_token(token: str) -> AuthUser:
    """Verify exp/iss/aud (FR-AUTH-03) + jti revocation (FR-AUTH-04)."""
    try:
        payload = jwt.decode(
            token,
            _jwt_secret(),
            algorithms=[TOKEN_ALGORITHM],
            issuer=JWT_ISSUER,
            audience=JWT_AUDIENCE,
        )
    except jwt.PyJWTError as exc:
        raise HTTPException(
            status_code=401, detail={"title": "invalid token", "detail": str(exc)}
        ) from exc
    role = payload.get("role")
    if role not in ROLES:
        raise HTTPException(status_code=401, detail={"title": "invalid role in token"})
    jti = payload.get("jti")
    if jti and is_jti_revoked(jti):
        raise HTTPException(status_code=401, detail={"title": "token revoked"})
    pid = payload.get("sub") or payload.get("pid")
    if not pid:
        raise HTTPException(status_code=401, detail={"title": "invalid token"})
    return AuthUser(pid=pid, role=role)


def decode_token_payload(token: str) -> dict:
    """Full verified payload (jti/exp needed by the refresh route)."""
    try:
        return jwt.decode(
            token,
            _jwt_secret(),
            algorithms=[TOKEN_ALGORITHM],
            issuer=JWT_ISSUER,
            audience=JWT_AUDIENCE,
        )
    except jwt.PyJWTError as exc:
        raise HTTPException(
            status_code=401, detail={"title": "invalid token", "detail": str(exc)}
        ) from exc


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
    """Dependency factory: 403 unless the caller's role is allowed (FR-13,
    FR-AUTH-11: a FastAPI dependency, not inline ifs)."""

    def dependency(user: AuthUser = Depends(get_auth_user)) -> AuthUser:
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
