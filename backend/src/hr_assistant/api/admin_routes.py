"""HR-only user admin (SRS v0.2.2 FR-AUTH-07): create / role / deactivate /
reset password — every change audited (FR-14). require_role is used as a
dependency, not inline ifs (FR-AUTH-11).
"""

from __future__ import annotations

from typing import Any

from fastapi import APIRouter, Depends, HTTPException
from pydantic import BaseModel, Field
from sqlalchemy.engine import Engine

from hr_assistant.api.deps import get_engine
from hr_assistant.platform.audit import audit as write_audit
from hr_assistant.platform.auth import ROLES, AuthUser, require_role
from hr_assistant.platform.identity.factory import get_identity_provider

router = APIRouter(prefix="/admin/users", tags=["admin"])


class CreateUserRequest(BaseModel):
    username: str = Field(min_length=3, max_length=64)
    password: str = Field(min_length=8, max_length=128)
    pid: str = Field(min_length=3, max_length=64)
    role: str


class UpdateUserRequest(BaseModel):
    role: str | None = None
    is_active: bool | None = None


class ResetPasswordRequest(BaseModel):
    new_password: str = Field(min_length=8, max_length=128)


def _provider(engine: Engine) -> Any:
    return get_identity_provider(engine)


@router.get("")
def list_users(
    engine: Engine = Depends(get_engine),
    user: AuthUser = Depends(require_role("hr")),
) -> dict:
    provider = _provider(engine)
    list_users_fn = getattr(provider, "list_users", None)
    if not callable(list_users_fn):
        raise HTTPException(
            status_code=501,
            detail={"title": "user listing requires the local identity provider"},
        )
    return {"users": list_users_fn()}


@router.post("")
def create_user(
    body: CreateUserRequest,
    engine: Engine = Depends(get_engine),
    user: AuthUser = Depends(require_role("hr")),
) -> dict:
    if body.role not in ROLES:
        raise HTTPException(status_code=422, detail={"title": f"role must be one of {ROLES}"})
    provider = _provider(engine)
    create_fn = getattr(provider, "create_user", None)
    if not callable(create_fn):
        raise HTTPException(
            status_code=501,
            detail={"title": "user creation requires the local identity provider"},
        )
    try:
        created = create_fn(body.username, body.password, body.pid, body.role)
    except ValueError as exc:
        raise HTTPException(status_code=422, detail={"title": str(exc)}) from exc
    from sqlalchemy.orm import Session

    with Session(engine) as s:
        write_audit(
            s,
            actor_pid=user.pid,
            action="admin.user.create",
            object_type="app_user",
            object_id=created["user_id"],
        )
        s.commit()
    return created


@router.patch("/{user_id}")
def update_user(
    user_id: str,
    body: UpdateUserRequest,
    engine: Engine = Depends(get_engine),
    user: AuthUser = Depends(require_role("hr")),
) -> dict:
    provider = _provider(engine)
    changed: dict[str, Any] = {}
    if body.role is not None:
        if body.role not in ROLES:
            raise HTTPException(status_code=422, detail={"title": f"role must be one of {ROLES}"})
        set_role = getattr(provider, "set_role", None)
        if not callable(set_role):
            raise HTTPException(status_code=501, detail={"title": "requires local provider"})
        if not set_role(user_id, body.role):
            raise HTTPException(status_code=404, detail={"title": "user not found"})
        changed["role"] = body.role
    if body.is_active is not None:
        set_active = getattr(provider, "set_active", None)
        if not callable(set_active):
            raise HTTPException(status_code=501, detail={"title": "requires local provider"})
        if not set_active(user_id, body.is_active):
            raise HTTPException(status_code=404, detail={"title": "user not found"})
        changed["is_active"] = body.is_active
    if not changed:
        raise HTTPException(status_code=422, detail={"title": "nothing to update"})
    from sqlalchemy.orm import Session

    with Session(engine) as s:
        write_audit(
            s,
            actor_pid=user.pid,
            action="admin.user.update",
            object_type="app_user",
            object_id=user_id,
        )
        s.commit()
    return {"user_id": user_id, **changed}


@router.post("/{user_id}/reset-password")
def reset_password(
    user_id: str,
    body: ResetPasswordRequest,
    engine: Engine = Depends(get_engine),
    user: AuthUser = Depends(require_role("hr")),
) -> dict:
    provider = _provider(engine)
    reset_fn = getattr(provider, "reset_password", None)
    if not callable(reset_fn):
        raise HTTPException(status_code=501, detail={"title": "requires local provider"})
    if not reset_fn(user_id, body.new_password):
        raise HTTPException(status_code=404, detail={"title": "user not found"})
    from sqlalchemy.orm import Session

    with Session(engine) as s:
        write_audit(
            s,
            actor_pid=user.pid,
            action="admin.user.reset_password",
            object_type="app_user",
            object_id=user_id,
        )
        s.commit()
    return {"user_id": user_id, "reset": True}
