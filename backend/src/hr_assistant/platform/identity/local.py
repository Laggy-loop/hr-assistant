"""Local identity provider (SRS v0.2.2 §5.2): app_user table + argon2id.

The ERP/Saman swap later replaces THIS adapter, not the app (§5.1).
`display_name` stays out of LLM payloads by adapter-layer rule (AGENTS.md 6).
"""

from __future__ import annotations

import uuid
from datetime import UTC, datetime
from typing import Any

from sqlalchemy import select
from sqlalchemy.engine import Engine
from sqlalchemy.orm import Session

from hr_assistant.platform.db.models import AppUser, Person, PersonIdentity
from hr_assistant.platform.identity.ports import Principal


def new_user_id() -> str:
    return f"u-{uuid.uuid4().hex[:12]}"


def hash_password(password: str) -> str:
    """argon2id hash (FR-AUTH-01). An existing argon2 hash passes through."""
    from argon2 import PasswordHasher

    if password.startswith("$argon2"):
        return password  # already hashed (defensive; admin flows send plaintext)
    return PasswordHasher().hash(password)


def verify_password(password_hash: str, password: str) -> bool:
    from argon2 import PasswordHasher
    from argon2.exceptions import InvalidHashError, VerificationError

    try:
        return PasswordHasher().verify(password_hash, password)
    except (InvalidHashError, VerificationError):
        return False


class LocalIdentityProvider:
    """Authenticates against the `app_user` table (alpha identity source)."""

    source = "local"

    def __init__(self, engine: Engine) -> None:
        self._engine = engine

    def authenticate(self, username: str, password: str) -> Principal | None:
        with Session(self._engine) as s:
            user = s.execute(
                select(AppUser).where(AppUser.username == username)
            ).scalar_one_or_none()
            if user is None or not user.is_active:
                return None
            if not verify_password(user.password_hash, password):
                return None
            person = s.get(Person, user.pid)
            identity = s.get(PersonIdentity, user.pid)
            display_name = (identity.display_name if identity else "") or user.username
            user.last_login_at = datetime.now(UTC)
            s.commit()
            return Principal(
                pid=user.pid,
                role=user.role,  # type: ignore[arg-type]
                display_name=display_name,
                manager_pid=person.manager_pid if person else None,
                source=self.source,
            )

    def get_principal(self, pid: str) -> Principal | None:
        with Session(self._engine) as s:
            person = s.get(Person, pid)
            if person is None:
                return None
            user = s.execute(
                select(AppUser).where(AppUser.pid == pid, AppUser.is_active)
            ).scalar_one_or_none()
            identity = s.get(PersonIdentity, pid)
            username = user.username if user else pid
            return Principal(
                pid=pid,
                role=person.role,  # type: ignore[arg-type]
                display_name=(identity.display_name if identity else "") or username,
                manager_pid=person.manager_pid,
                source=self.source,
            )

    def list_team(self, manager_pid: str) -> set[str]:
        with Session(self._engine) as s:
            rows = s.execute(select(Person.pid).where(Person.manager_pid == manager_pid)).all()
            return {r[0] for r in rows}

    # --- admin operations (FR-AUTH-07; audit logging happens at the API layer) ---

    def create_user(
        self,
        username: str,
        password: str,
        pid: str,
        role: str,
    ) -> dict[str, Any]:
        with Session(self._engine) as s:
            exists = s.execute(
                select(AppUser.user_id).where(AppUser.username == username)
            ).scalar_one_or_none()
            if exists:
                raise ValueError(f"username {username!r} already exists")
            if s.get(Person, pid) is None:
                raise ValueError(f"pid {pid!r} has no person record (run seed first)")
            user = AppUser(
                user_id=new_user_id(),
                username=username,
                password_hash=hash_password(password),
                pid=pid,
                role=role,
                is_active=True,
            )
            s.add(user)
            s.commit()
            return {"user_id": user.user_id, "username": username, "pid": pid, "role": role}

    def set_role(self, user_id: str, role: str) -> bool:
        with Session(self._engine) as s:
            user = s.get(AppUser, user_id)
            if user is None:
                return False
            user.role = role
            s.commit()
            return True

    def set_active(self, user_id: str, is_active: bool) -> bool:
        with Session(self._engine) as s:
            user = s.get(AppUser, user_id)
            if user is None:
                return False
            user.is_active = is_active
            s.commit()
            return True

    def reset_password(self, user_id: str, new_password: str) -> bool:
        with Session(self._engine) as s:
            user = s.get(AppUser, user_id)
            if user is None:
                return False
            user.password_hash = hash_password(new_password)
            s.commit()
            return True

    def list_users(self) -> list[dict[str, Any]]:
        with Session(self._engine) as s:
            rows = s.execute(select(AppUser).order_by(AppUser.created_at)).scalars().all()
            return [
                {
                    "user_id": u.user_id,
                    "username": u.username,
                    "pid": u.pid,
                    "role": u.role,
                    "is_active": u.is_active,
                    "last_login_at": u.last_login_at.isoformat() if u.last_login_at else None,
                }
                for u in rows
            ]


# --- demo test accounts (v0.2.3): replace the demo role BUTTONS ------------------

# Public demo credential (dev/test/demo only) - also used by scripts/demo_seed.py.
DEMO_PASSWORD = "تست"

# (username, internal person id, role) - every account uses DEMO_PASSWORD
DEMO_ACCOUNTS: tuple[tuple[str, str, str], ...] = (
    ("کاربر", "intro", "employee"),
    ("مدیر", "mgr", "manager"),
    ("منابع انسانی", "hr", "hr"),
    ("مدیرعامل", "ceo", "ceo"),
)


def seed_demo_users(engine: Engine) -> int:
    """Idempotently create the Persian demo accounts (dev/test/demo envs only).

    The accounts map onto the seeded synthetic persons so RBAC/team scoping
    behaves exactly like the demo roles did."""
    from hr_assistant.core.ids import pseudonymize

    created = 0
    with Session(engine) as s:
        for username, internal, role in DEMO_ACCOUNTS:
            existing = s.execute(
                select(AppUser.user_id).where(AppUser.username == username)
            ).scalar_one_or_none()
            if existing:
                continue
            pid = pseudonymize(internal)
            if s.get(Person, pid) is None:
                continue  # people not seeded yet — /dev/seed will retry later
            s.add(
                AppUser(
                    user_id=new_user_id(),
                    username=username,
                    password_hash=hash_password(DEMO_PASSWORD),
                    pid=pid,
                    role=role,
                    is_active=True,
                )
            )
            created += 1
        s.commit()
    return created
