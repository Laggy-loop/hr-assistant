"""SRS v0.2.2 §5 auth tests — AT-AUTH-01..06.

Runs against the compose Postgres (like the other integration tests):
- AT-AUTH-01 /qa/chat without token -> 401
- AT-AUTH-02 body asker_pid is IGNORED; pid comes from the token (D6)
- AT-AUTH-03 expired / wrong-aud / revoked-jti tokens -> 401
- AT-AUTH-04 pilot env + dev JWT secret -> the app refuses to start
- AT-AUTH-05 HR creates a user -> that user logs in via /auth/login
- AT-AUTH-06 IDENTITY_PROVIDER=erp -> clear NotImplementedError at startup
"""

from __future__ import annotations

import os
import uuid
from datetime import UTC, datetime, timedelta
from pathlib import Path

os.environ.setdefault("EMBED_PROVIDER", "mock")
os.environ.setdefault("LLM_PROVIDER", "fake")
# test config: retrieval gate OFF (mock embeddings cannot be calibrated)
os.environ.setdefault(
    "CONFIG_DIR",
    str(Path(__file__).resolve().parents[3] / "config-test"),
)

import pytest  # noqa: E402
from alembic import command as alembic_command  # noqa: E402
from alembic import config as alembic_config  # noqa: E402
from fastapi.testclient import TestClient  # noqa: E402
from sqlalchemy import create_engine  # noqa: E402
from sqlalchemy.orm import Session  # noqa: E402

from hr_assistant.core.ids import pseudonymize  # noqa: E402
from hr_assistant.platform.db.models import AppUser  # noqa: E402
from hr_assistant.platform.db.seed import seed  # noqa: E402
from hr_assistant.platform.identity.local import hash_password  # noqa: E402

DB_URL = os.environ.get(
    "DATABASE_URL", "postgresql://hr_assistant:hr_assistant_dev@localhost:5432/hr_assistant"
)
ROOT = os.path.dirname(os.path.dirname(os.path.dirname(os.path.dirname(__file__))))


def _db_reachable(url: str) -> bool:
    try:
        create_engine(url, connect_args={"connect_timeout": 3}).connect().close()
        return True
    except Exception:
        return False


DB_UP = _db_reachable(DB_URL)
pytestmark = pytest.mark.skipif(not DB_UP, reason="compose Postgres not reachable")


@pytest.fixture(scope="module")
def migrated_engine():
    cfg = alembic_config.Config(os.path.join(ROOT, "backend", "alembic.ini"))
    cfg.set_main_option("script_location", os.path.join(ROOT, "backend", "migrations"))
    alembic_command.upgrade(cfg, "head")
    yield create_engine(DB_URL)


@pytest.fixture(scope="module")
def corpus(tmp_path_factory):
    """Synthetic people + policies, generated into tmp if not already present."""
    from pathlib import Path

    from data.synthetic.generate import DEFAULT_OUT, generate

    if (DEFAULT_OUT / "policies").exists():
        return DEFAULT_OUT
    out = tmp_path_factory.mktemp("corpus")
    generate(out_dir=out)
    return Path(out)


@pytest.fixture(scope="module")
def client_with_user(migrated_engine, corpus):
    """App client + one real local user (password login works)."""
    seed(migrated_engine, corpus / "people.json")
    username = f"auth-test-{uuid.uuid4().hex[:6]}"
    password = "correct-horse-9"
    hr_pid = pseudonymize("hr")
    with Session(migrated_engine) as s:
        s.add(
            AppUser(
                user_id=f"u-{uuid.uuid4().hex[:12]}",
                username=username,
                password_hash=hash_password(password),
                pid=hr_pid,
                role="hr",
                is_active=True,
            )
        )
        s.commit()
    from hr_assistant.api.app import create_app

    app = create_app()
    return TestClient(app), username, password


# --- AT-AUTH-01 ------------------------------------------------------------------


def test_at_auth_01_chat_without_token_is_401(client_with_user) -> None:
    client, _username, _password = client_with_user
    resp = client.post("/api/v1/qa/chat", json={"question": "سهمیه مرخصی چند روز است؟"})
    assert resp.status_code == 401


# --- AT-AUTH-02 ------------------------------------------------------------------


def test_at_auth_02_body_asker_pid_ignored_pid_from_token(migrated_engine, monkeypatch) -> None:
    from hr_assistant.api.app import create_app
    from hr_assistant.platform.auth import AuthUser, create_token, get_auth_user

    app = create_app()
    intro_pid = pseudonymize("intro")
    app.dependency_overrides[get_auth_user] = lambda: AuthUser(pid=intro_pid, role="employee")
    # fake the graph so no LLM/embedding work happens; capture the asker pid
    import hr_assistant.features.qa.api as qa_api

    captured: dict = {}

    def _fake_run(**kwargs):
        captured.update(kwargs)
        return {
            "answer": {"status": "answered", "text_fa": "ok", "citations": []},
            "q_id": "q-x",
            "conversation_id": "conv-x",
            "trace": [],
        }

    monkeypatch.setattr(qa_api, "run_answer_graph", _fake_run)
    client = TestClient(app)
    other_pid = pseudonymize("mgr")
    resp = client.post(
        "/api/v1/qa/chat",
        json={"question": "سهمیه مرخصی چند روز است؟", "asker_pid": other_pid},
        headers={
            "Authorization": f"Bearer {create_token(AuthUser(pid=intro_pid, role='employee'))}"
        },
    )
    assert resp.status_code == 200
    assert captured["asker_pid"] == intro_pid  # token pid, NOT the body value
    assert captured["asker_pid"] != other_pid


# --- AT-AUTH-03 ------------------------------------------------------------------


def _bearer(pid: str, role: str = "employee", **claims) -> str:
    from hr_assistant.platform.auth import AuthUser, create_token

    return create_token(AuthUser(pid=pid, role=role), **claims)


def test_at_auth_03_expired_wrong_aud_revoked_jti_all_401(migrated_engine) -> None:
    import jwt as pyjwt

    from hr_assistant.api.app import create_app
    from hr_assistant.platform.auth import JWT_AUDIENCE, JWT_ISSUER, _jwt_secret, revoke_jti

    app = create_app()
    client = TestClient(app)
    pid = pseudonymize("intro")

    # expired access token (negative TTL)
    expired = _bearer(pid, token_type="access", ttl_seconds=-10)
    assert (
        client.get(
            "/api/v1/qa/questions/unanswered", headers={"Authorization": f"Bearer {expired}"}
        ).status_code
        == 401
    )

    # wrong audience
    wrong_aud = pyjwt.encode(
        {
            "sub": pid,
            "role": "employee",
            "exp": datetime.now(UTC) + timedelta(minutes=5),
            "jti": uuid.uuid4().hex,
            "iss": JWT_ISSUER,
            "aud": "other-app",
        },
        _jwt_secret(),
        algorithm="HS256",
    )
    assert (
        client.get(
            "/api/v1/qa/questions/unanswered", headers={"Authorization": f"Bearer {wrong_aud}"}
        ).status_code
        == 401
    )

    # revoked jti (logout/rotation path)
    live = _bearer(pid, role="hr")
    payload = pyjwt.decode(
        live, _jwt_secret(), algorithms=["HS256"], issuer=JWT_ISSUER, audience=JWT_AUDIENCE
    )
    revoke_jti(payload["jti"], datetime.fromtimestamp(payload["exp"], tz=UTC))
    assert (
        client.get(
            "/api/v1/qa/questions/unanswered", headers={"Authorization": f"Bearer {live}"}
        ).status_code
        == 401
    )


# --- AT-AUTH-04 ------------------------------------------------------------------


def test_at_auth_04_pilot_with_dev_secret_refuses_to_start(monkeypatch) -> None:
    monkeypatch.setenv("ENVIRONMENT", "pilot")
    monkeypatch.setenv("JWT_SECRET", "")  # dev default would be used -> refused
    from hr_assistant.api.app import create_app
    from hr_assistant.core.settings import get_settings

    get_settings.cache_clear()  # force a fresh Settings from the patched env
    try:
        with pytest.raises(RuntimeError, match="JWT_SECRET"):
            create_app()
    finally:
        get_settings.cache_clear()


# --- AT-AUTH-05 ------------------------------------------------------------------


def test_at_auth_05_hr_creates_user_then_user_logs_in(client_with_user) -> None:
    client, username, password = client_with_user
    # login as the HR user created in the fixture
    resp = client.post("/api/v1/auth/login", json={"username": username, "password": password})
    assert resp.status_code == 200
    body = resp.json()
    assert body["access_token"] and body["expires_in"] == 900  # 15 min (FR-AUTH-02)
    assert resp.cookies.get("hr_refresh")  # FR-AUTH-10 httpOnly cookie

    hr_headers = {"Authorization": f"Bearer {body['access_token']}"}

    # HR creates ANOTHER user via the admin API (FR-AUTH-07)
    seed_pid = pseudonymize("intro")
    new_username = f"created-{uuid.uuid4().hex[:6]}"
    create = client.post(
        "/api/v1/admin/users",
        json={
            "username": new_username,
            "password": "new-user-pass-1",
            "pid": seed_pid,
            "role": "employee",
        },
        headers=hr_headers,
    )
    assert create.status_code == 200, create.text

    # the new user logs in (AT-AUTH-05 end of flow)
    login2 = client.post(
        "/api/v1/auth/login", json={"username": new_username, "password": "new-user-pass-1"}
    )
    assert login2.status_code == 200
    employee_token = login2.json()["access_token"]

    # role-scoped view: employee cannot list users (403), HR can (200)
    assert (
        client.get(
            "/api/v1/admin/users", headers={"Authorization": f"Bearer {employee_token}"}
        ).status_code
        == 403
    )
    assert client.get("/api/v1/admin/users", headers=hr_headers).status_code == 200

    # wrong password -> 401; five failures -> 429 (FR-AUTH-09)
    for _ in range(5):
        bad = client.post(
            "/api/v1/auth/login", json={"username": username, "password": "wrong-pass"}
        )
        assert bad.status_code == 401
    limited = client.post("/api/v1/auth/login", json={"username": username, "password": password})
    assert limited.status_code == 429


# --- AT-AUTH-06 ------------------------------------------------------------------


def test_at_auth_06_identity_provider_erp_startup_error(monkeypatch) -> None:
    monkeypatch.setenv("IDENTITY_PROVIDER", "erp")
    from hr_assistant.api.app import create_app
    from hr_assistant.core.settings import get_settings

    get_settings.cache_clear()  # force a fresh Settings from the patched env
    try:
        with pytest.raises(NotImplementedError, match="IDENTITY_PROVIDER=erp"):
            create_app()
    finally:
        get_settings.cache_clear()


# --- FR-AUTH-04: refresh rotation + logout revoke ---------------------------------


def test_auth_refresh_rotates_and_logout_revokes(migrated_engine, client_with_user) -> None:
    # dedicated user: the FR-AUTH-09 rate limiter is per-username and the
    # AT-AUTH-05 test deliberately trips it on ITS username
    client, _u, _p = client_with_user
    from sqlalchemy.orm import Session as _S

    username, password = f"rotate-{uuid.uuid4().hex[:6]}", "rotation-pass-9"
    with _S(migrated_engine) as s:
        s.add(
            AppUser(
                user_id=f"u-{uuid.uuid4().hex[:12]}",
                username=username,
                password_hash=hash_password(password),
                pid=pseudonymize("intro"),
                role="employee",
                is_active=True,
            )
        )
        s.commit()
    login = client.post("/api/v1/auth/login", json={"username": username, "password": password})
    assert login.status_code == 200, login.text
    refresh_token = login.json()["refresh_token"]

    # rotate: old refresh token works once
    first = client.post(
        "/api/v1/auth/refresh", json=None, headers={"Authorization": f"Bearer {refresh_token}"}
    )
    assert first.status_code == 200

    # old refresh token is now revoked -> 401
    second = client.post(
        "/api/v1/auth/refresh", headers={"Authorization": f"Bearer {refresh_token}"}
    )
    assert second.status_code == 401

    # logout revokes the NEW access token
    new_access = first.json()["access_token"]
    logout = client.post("/api/v1/auth/logout", headers={"Authorization": f"Bearer {new_access}"})
    assert logout.status_code == 200
    after = client.get("/api/v1/admin/users", headers={"Authorization": f"Bearer {new_access}"})
    assert after.status_code == 401
