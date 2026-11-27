"""M5 acceptance tests — RBAC (AT-RBAC-01..03), audit (AT-AUD-01),
notice (AT-NOTICE-01/02), HR endpoints (documents/minutes/unanswered)."""

from __future__ import annotations

import os
from pathlib import Path

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import create_engine, select
from sqlalchemy.orm import Session

os.environ.setdefault("EMBED_PROVIDER", "mock")
os.environ.setdefault("LLM_PROVIDER", "fake")
# test config: retrieval gate OFF (mock embeddings cannot be calibrated)
os.environ.setdefault(
    "CONFIG_DIR",
    str(Path(__file__).resolve().parents[3] / "config-test"),
)

from alembic import command as alembic_command  # noqa: E402
from alembic import config as alembic_config  # noqa: E402
from data.synthetic.generate import generate  # noqa: E402

from hr_assistant.api.app import create_app  # noqa: E402
from hr_assistant.core.settings import Settings  # noqa: E402
from hr_assistant.features.alerts.service import recompute_alerts  # noqa: E402
from hr_assistant.platform.db.models import (  # noqa: E402
    Alert,  # noqa: E402
    AuditLog,
    NoticeAck,
    Person,
)
from hr_assistant.platform.db.seed import seed  # noqa: E402
from hr_assistant.platform.llm.adapter import LLMAdapter  # noqa: E402

DB_URL = os.environ.get(
    "DATABASE_URL", "postgresql://hr_assistant:hr_assistant_dev@localhost:5432/hr_assistant"
)
ROOT = Path(__file__).parents[3]
DEV = Settings(environment="dev", _env_file=None)  # type: ignore[call-arg]


def _db_reachable(url: str) -> bool:
    try:
        create_engine(url, connect_args={"connect_timeout": 3}).connect().close()
        return True
    except Exception:
        return False


DB_UP = _db_reachable(DB_URL)
pytestmark = pytest.mark.skipif(not DB_UP, reason="compose Postgres not reachable")


@pytest.fixture(scope="module")
def migrated_engine(tmp_path_factory):
    cfg = alembic_config.Config(str(ROOT / "backend" / "alembic.ini"))
    cfg.set_main_option("script_location", str(ROOT / "backend" / "migrations"))
    alembic_command.upgrade(cfg, "head")
    yield create_engine(DB_URL)


@pytest.fixture(scope="module")
def corpus(tmp_path_factory) -> Path:
    if Path("data/synthetic/generated/policies").exists():
        return Path("data/synthetic/generated")
    out = tmp_path_factory.mktemp("gen")
    generate(out_dir=out, golden_path=out / "golden_f1.jsonl")
    return out


@pytest.fixture(scope="module")
def client(migrated_engine, corpus) -> TestClient:
    """Dev-env app on the migrated DB, with demo alerts already computed."""
    seed(migrated_engine, corpus / "people.json")
    recompute_alerts(
        engine=migrated_engine,
        adapter=LLMAdapter(provider="fake"),
        generated_dir=corpus,
    )
    return TestClient(create_app(DEV))


def _login(client: TestClient, role: str) -> dict:
    resp = client.post("/api/v1/auth/demo-login", json={"role": role})
    assert resp.status_code == 200, resp.text
    return {"Authorization": f"Bearer {resp.json()['access_token']}"}


def _alert_id(client: TestClient, headers: dict) -> str:
    resp = client.get("/api/v1/alerts", headers=headers)
    assert resp.status_code == 200, resp.text
    alerts = resp.json()["alerts"]
    assert alerts, "fixture produced no alerts"
    return alerts[0]["alert_id"]


# --- auth ----------------------------------------------------------------------


def test_demo_login_all_roles(client) -> None:
    for role in ("employee", "manager", "hr", "ceo"):
        resp = client.post("/api/v1/auth/demo-login", json={"role": role})
        assert resp.status_code == 200
        assert resp.json()["role"] == role


def test_bad_token_401(client) -> None:
    resp = client.get("/api/v1/alerts", headers={"Authorization": "Bearer not-a-jwt"})
    assert resp.status_code == 401
    resp = client.get("/api/v1/alerts")
    assert resp.status_code == 401


# --- AT-RBAC-01: employee gets 403 on alerts (including about self) ------------


def test_employee_403_on_alerts(client) -> None:
    headers = _login(client, "employee")
    assert client.get("/api/v1/alerts", headers=headers).status_code == 403
    # even a specific alert id is forbidden
    hr_headers = _login(client, "hr")
    some_id = _alert_id(client, hr_headers)
    assert client.get(f"/api/v1/alerts/{some_id}", headers=headers).status_code == 403


# --- AT-RBAC-02: manager sees own team only -------------------------------------


def test_manager_sees_own_team_only(client) -> None:
    headers = _login(client, "manager")
    resp = client.get("/api/v1/alerts", headers=headers)
    assert resp.status_code == 200
    pids = {a["pid"] for a in resp.json()["alerts"]}
    from hr_assistant.core.ids import pseudonymize

    team = {pseudonymize(k) for k in ("intro", "talk", "new", "ctrl", "inf")}
    # P-MGR's own tier-C alert (pending_hr) is also theirs — every returned pid
    # must be a team member or the manager themselves.
    assert pids <= team | {pseudonymize("mgr")}
    with Session(create_engine(DB_URL)) as s:
        all_pids = {row[0] for row in s.execute(select(Person.pid)).all()}
    non_team = {p for p in all_pids if p not in team | {pseudonymize("mgr")}}
    if non_team:  # someone outside the team had an alert -> must NOT be visible
        assert not (pids & non_team)


# --- AT-RBAC-03: CEO sees all ---------------------------------------------------


def test_ceo_sees_all_alerts(client) -> None:
    hr_headers = _login(client, "hr")
    total = client.get("/api/v1/alerts", headers=hr_headers).json()["count"]
    ceo_headers = _login(client, "ceo")
    resp = client.get("/api/v1/alerts", headers=ceo_headers)
    assert resp.status_code == 200
    assert resp.json()["count"] == total


# --- tier C approval flow (FR-10) ------------------------------------------------


def test_tier_c_approval_flow(client, migrated_engine) -> None:
    hr_headers = _login(client, "hr")
    mgr_headers = _login(client, "manager")
    # other tests may have approved the tier-C alert; restore pending state
    with Session(migrated_engine) as s:
        for a in s.execute(select(Alert).where(Alert.tier == "C")).scalars().all():
            a.status = "pending_hr"
        s.commit()
    # find the pending_hr (tier C) alert
    resp = client.get("/api/v1/alerts", headers=hr_headers)
    pending = [a for a in resp.json()["alerts"] if a["status"] == "pending_hr"]
    assert pending, "fixture must include a tier-C pending_hr alert"
    alert_id = pending[0]["alert_id"]

    # manager cannot see it before approval (hidden from manager view)
    mgr_view = client.get("/api/v1/alerts", headers=mgr_headers).json()["alerts"]
    assert all(a["alert_id"] != alert_id for a in mgr_view)

    # only HR approves
    assert client.post(f"/api/v1/alerts/{alert_id}/approve", headers=mgr_headers).status_code == 403
    approve = client.post(f"/api/v1/alerts/{alert_id}/approve", headers=hr_headers)
    assert approve.status_code == 200 and approve.json()["status"] == "visible"

    # after approval the alert is VISIBLE (hr/ceo) but still never shown to the
    # manager it is about — hybrid transparency: nobody sees alerts about
    # themselves (§2 matrix, FR-15)
    mgr_view = client.get("/api/v1/alerts", headers=mgr_headers).json()["alerts"]
    assert all(a["alert_id"] != alert_id for a in mgr_view)
    detail = client.get(f"/api/v1/alerts/{alert_id}", headers=hr_headers).json()
    assert detail["status"] == "visible"


# --- feedback RBAC + persistence (AT-F2-07 / FR-11) ------------------------------


def test_feedback_rbac_and_persistence(client) -> None:
    hr_headers = _login(client, "hr")
    alert_id = _alert_id(client, hr_headers)
    emp_headers = _login(client, "employee")
    ceo_headers = _login(client, "ceo")
    mgr_headers = _login(client, "manager")

    assert (
        client.post(
            f"/api/v1/alerts/{alert_id}/feedback",
            headers=emp_headers,
            json={"label": "useful"},
        ).status_code
        == 403
    )
    assert (
        client.post(
            f"/api/v1/alerts/{alert_id}/feedback",
            headers=ceo_headers,
            json={"label": "useful"},
        ).status_code
        == 403
    )  # TBD per Q7 -> denied
    ok = client.post(
        f"/api/v1/alerts/{alert_id}/feedback",
        headers=hr_headers,
        json={"label": "useful"},
    )
    assert ok.status_code == 200
    # manager feedback on own team's alert
    assert (
        client.post(
            f"/api/v1/alerts/{alert_id}/feedback",
            headers=mgr_headers,
            json={"label": "not_relevant"},
        ).status_code
        == 200
    )
    detail = client.get(f"/api/v1/alerts/{alert_id}", headers=hr_headers).json()
    assert {"by_pid": detail["feedback"][0]["by_pid"], "label": "useful"} in detail["feedback"]


# --- AT-AUD-01: every action writes a row ----------------------------------------


def test_audit_rows_written_for_actions(client, migrated_engine) -> None:
    hr_headers = _login(client, "hr")
    before = _count_audit(migrated_engine)
    alert_id = _alert_id(client, hr_headers)
    client.get(f"/api/v1/alerts/{alert_id}", headers=hr_headers)  # alert.read
    client.post(
        f"/api/v1/alerts/{alert_id}/feedback", headers=hr_headers, json={"label": "useful"}
    )  # alert.feedback
    client.post("/api/v1/me/notice/ack", headers=hr_headers)  # notice.ack
    after = _count_audit(migrated_engine)
    assert after >= before + 3
    actions = {row.action for row in _audit_rows(migrated_engine)}
    assert {"alert.read", "alert.feedback", "notice.ack"} <= actions


def _count_audit(url: str) -> int:
    with Session(url) as s:
        return len(s.execute(select(AuditLog)).scalars().all())


def _audit_rows(url: str) -> list[AuditLog]:
    with Session(url) as s:
        return list(s.execute(select(AuditLog)).scalars().all())


# --- AT-NOTICE-01/02: notice ack stored; data-categories never alert content -----


def test_notice_ack_stored(client) -> None:
    headers = _login(client, "employee")
    notice = client.get("/api/v1/me/notice", headers=headers).json()
    assert notice["version"] and notice["body_fa"]
    ack = client.post("/api/v1/me/notice/ack", headers=headers)
    assert ack.status_code == 200 and ack.json()["acknowledged"] is True
    with Session(create_engine(DB_URL)) as s:
        rows = s.execute(select(NoticeAck)).scalars().all()
        assert rows  # at least one ack exists
        assert any(r.notice_version == notice["version"] for r in rows)


def test_data_categories_never_include_alert_content(client) -> None:
    headers = _login(client, "employee")
    resp = client.get("/api/v1/me/data-categories", headers=headers)
    assert resp.status_code == 200
    body = resp.json()
    assert body["categories_fa"], "categories list must not be empty"
    forbidden_keys = {"alerts", "alert_id", "tier", "evidence", "explanation_fa"}
    assert not (set(body.keys()) & forbidden_keys)


# --- HR endpoints: unanswered questions + documents + minutes upload --------------


def test_unanswered_questions_hr_only(client) -> None:
    emp_headers = _login(client, "employee")
    assert client.get("/api/v1/qa/questions/unanswered", headers=emp_headers).status_code == 403
    hr_headers = _login(client, "hr")
    resp = client.get("/api/v1/qa/questions/unanswered", headers=hr_headers)
    assert resp.status_code == 200
    assert isinstance(resp.json()["questions"], list)


def test_document_upload_hr_only_and_versioning(client, corpus) -> None:
    emp_headers = _login(client, "employee")
    docx = corpus / "policies" / "doc-leave-v2.docx"
    with docx.open("rb") as fh:
        resp = client.post(
            "/api/v1/qa/documents",
            headers=emp_headers,
            files={
                "file": (
                    "doc-leave-v2.docx",
                    fh,
                    "application/vnd.openxmlformats-officedocument.wordprocessingml.document",
                )
            },
        )
    assert resp.status_code == 403

    hr_headers = _login(client, "hr")
    with docx.open("rb") as fh:
        resp = client.post(
            "/api/v1/qa/documents",
            headers=hr_headers,
            files={
                "file": (
                    "doc-leave-v2.docx",
                    fh,
                    "application/vnd.openxmlformats-officedocument.wordprocessingml.document",
                )
            },
        )
    assert resp.status_code == 200, resp.text
    assert resp.json()["doc_id"] == "doc-leave" and resp.json()["version"] == "v2"
    # re-upload marks superseded correctly (idempotent FR-03)
    with docx.open("rb") as fh:
        resp = client.post(
            "/api/v1/qa/documents",
            headers=hr_headers,
            files={
                "file": (
                    "doc-leave-v2.docx",
                    fh,
                    "application/vnd.openxmlformats-officedocument.wordprocessingml.document",
                )
            },
        )
    assert resp.status_code == 200


def test_minutes_upload_hr_only_and_rejects_garbage(client, corpus, tmp_path, monkeypatch) -> None:
    hr_headers = _login(client, "hr")
    monkeypatch.setenv("MINUTES_ROSTER_PATH", str(corpus / "people.json"))
    garbage = tmp_path / "garbage.docx"
    from docx import Document as DocxDocument

    doc = DocxDocument()
    doc.add_paragraph("بدون ساختار")
    doc.save(str(garbage))
    with garbage.open("rb") as fh:
        resp = client.post(
            "/api/v1/alerts/minutes",
            headers=hr_headers,
            files={
                "file": (
                    "garbage.docx",
                    fh,
                    "application/vnd.openxmlformats-officedocument.wordprocessingml.document",
                )
            },
        )
    assert resp.status_code == 422  # AT-F2-08 reject path
    good = sorted((corpus / "minutes").glob("meeting-*.docx"))[0]
    with good.open("rb") as fh:
        resp = client.post(
            "/api/v1/alerts/minutes",
            headers=hr_headers,
            files={
                "file": (
                    "meeting.docx",
                    fh,
                    "application/vnd.openxmlformats-officedocument.wordprocessingml.document",
                )
            },
        )
    assert resp.status_code == 200, resp.text
    assert resp.json()["events_persisted"] >= 2
