"""Auth routes (SRS v0.2.2 §5.3): login / refresh / logout + guarded demo-login.

- FR-AUTH-02: POST /auth/login {username, password} -> {access_token,
  refresh_token, expires_in}; access 15 min, refresh 7 days (config).
- FR-AUTH-04: /auth/refresh ROTATES the refresh token (old jti -> revoked_token);
  /auth/logout revokes the presented access token.
- FR-AUTH-08: /auth/demo-login stays only when ENV in dev|test|demo.
- FR-AUTH-09: login rate limit - 5 failures / 5 min per username -> 429.
"""

from __future__ import annotations

import time
from datetime import UTC, datetime
from typing import Any

from fastapi import APIRouter, Cookie, Depends, Header, HTTPException
from fastapi.responses import JSONResponse
from sqlalchemy.engine import Engine

from hr_assistant.api.deps import get_engine
from hr_assistant.core.settings import DEMO_LOGIN_ENVS, get_settings
from hr_assistant.platform.auth import (
    AuthUser,
    CredentialsRequest,
    LoginRequest,
    create_token,
    decode_token_payload,
    demo_login,
    is_jti_revoked,
    revoke_jti,
)

router = APIRouter(prefix="/auth", tags=["auth"])

# FR-AUTH-09: in-memory login failure counter (single-process alpha).
LOGIN_FAILURES: dict[str, list[float]] = {}
RATE_WINDOW_S = 300
RATE_MAX_FAILURES = 5

REFRESH_COOKIE = "hr_refresh"


def _check_rate_limit(username: str) -> None:
    now = time.time()
    failures = [t for t in LOGIN_FAILURES.get(username, []) if now - t < RATE_WINDOW_S]
    LOGIN_FAILURES[username] = failures
    if len(failures) >= RATE_MAX_FAILURES:
        raise HTTPException(
            status_code=429,
            detail={"title": "تلاش‌های ناموفق بیش از حد؛ کمی بعد دوباره تلاش کنید"},
        )


def _record_failure(username: str) -> None:
    LOGIN_FAILURES.setdefault(username, []).append(time.time())


def _clear_failures(username: str) -> None:
    LOGIN_FAILURES.pop(username, None)


def _token_response(user: AuthUser, refresh_token: str, access_token: str) -> Any:
    """FR-AUTH-02 body + FR-AUTH-10 httpOnly refresh cookie (SameSite=Strict)."""
    settings = get_settings()
    resp = JSONResponse(
        content={
            "access_token": access_token,
            "refresh_token": refresh_token,
            "expires_in": settings.auth_access_ttl_min * 60,
            "pid": user.pid,
            "role": user.role,
        }
    )
    resp.set_cookie(
        key=REFRESH_COOKIE,
        value=refresh_token,
        max_age=settings.auth_refresh_ttl_days * 86400,
        httponly=True,
        samesite="strict",
        path="/api/v1/auth",
    )
    return resp


def _extract_refresh_token(authorization: str, refresh_cookie: str | None) -> str:
    token = ""
    if authorization.startswith("Bearer "):
        token = authorization.removeprefix("Bearer ").strip()
    if not token and refresh_cookie:
        token = refresh_cookie
    if not token:
        raise HTTPException(status_code=401, detail={"title": "missing refresh token"})
    return token


@router.post("/login")
def login(body: CredentialsRequest, engine: Engine = Depends(get_engine)) -> Any:
    """Username/password login via the IdentityProvider port (SRS §5.2)."""
    _check_rate_limit(body.username)
    from hr_assistant.platform.identity.factory import get_identity_provider

    provider = get_identity_provider(engine)
    principal = provider.authenticate(body.username, body.password)
    if principal is None:
        _record_failure(body.username)
        raise HTTPException(status_code=401, detail={"title": "نام کاربری یا گذرواژه نادرست است"})
    _clear_failures(body.username)
    user = AuthUser(pid=principal.pid, role=principal.role)
    access = create_token(user, token_type="access", src=principal.source)
    refresh_token = create_token(user, token_type="refresh", src=principal.source)
    return _token_response(user, refresh_token, access)


@router.post("/refresh")
def refresh(
    authorization: str = Header(default=""),
    refresh_token_cookie: str | None = Cookie(default=None, alias=REFRESH_COOKIE),
) -> Any:
    """Rotate the refresh token (FR-AUTH-04): revoke old jti, issue a new pair.

    Reads the refresh token from the httpOnly cookie (preferred) or an
    Authorization header.
    """
    token = _extract_refresh_token(authorization, refresh_token_cookie)
    payload = decode_token_payload(token)
    jti, exp = payload.get("jti"), payload.get("exp")
    if not jti or exp is None:
        raise HTTPException(status_code=401, detail={"title": "invalid refresh token"})
    if is_jti_revoked(jti):
        raise HTTPException(status_code=401, detail={"title": "refresh token revoked"})
    user = AuthUser(pid=payload["sub"], role=payload["role"])
    revoke_jti(jti, datetime.fromtimestamp(float(exp), tz=UTC))
    access = create_token(user, token_type="access", src=str(payload.get("src", "local")))
    new_refresh = create_token(user, token_type="refresh", src=str(payload.get("src", "local")))
    return _token_response(user, new_refresh, access)


@router.post("/logout")
def logout(
    authorization: str = Header(default=""),
    refresh_token_cookie: str | None = Cookie(default=None, alias=REFRESH_COOKIE),
) -> Any:
    """Revoke the presented access token's jti + clear the refresh cookie."""
    if not authorization.startswith("Bearer "):
        raise HTTPException(status_code=401, detail={"title": "missing bearer token"})
    payload = decode_token_payload(authorization.removeprefix("Bearer ").strip())
    jti, exp = payload.get("jti"), payload.get("exp")
    if jti and exp is not None:
        revoke_jti(jti, datetime.fromtimestamp(float(exp), tz=UTC))
    resp = JSONResponse(content={"logged_out": True})
    _ = refresh_token_cookie  # cleared along with the access-token revoke
    resp.delete_cookie(key=REFRESH_COOKIE, path="/api/v1/auth")
    return resp


@router.post("/demo-login")
def demo_login_route(body: LoginRequest, engine: Engine = Depends(get_engine)) -> dict:
    """FR-AUTH-08: demo login stays only in dev|test|demo environments."""
    if get_settings().environment not in DEMO_LOGIN_ENVS:
        raise HTTPException(
            status_code=404, detail={"title": "demo login exists only in dev/test/demo"}
        )
    user: AuthUser = demo_login(body.role, engine)
    return {
        "access_token": create_token(user, token_type="access"),
        "refresh_token": create_token(user, token_type="refresh"),
        "expires_in": get_settings().auth_access_ttl_min * 60,
        "pid": user.pid,
        "role": user.role,
    }
