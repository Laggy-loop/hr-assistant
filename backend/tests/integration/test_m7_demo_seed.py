"""M7 acceptance: the one-call demo dataset and the alerts-view payload.

- AT-DEMO-SEED-01: POST /dev/reset rebuilds the WHOLE demo dataset - demo
  accounts included (TRUNCATE ... CASCADE empties app_user through its FK)
- AT-DEMO-SEED-02: the knowledge base is seeded at v1 only while empty; a
  re-seed after the "HR uploads v2" beat never resurrects the superseded v1
- AT-DEMO-SEED-03: the seeded documents keep their category (ministry law is
  not filed as company policy) and every chunk names its embedding model
- AT-ALERT-NAME-01: alerts carry display_name for the detail roles (HR, the
  manager's own team), never for the CEO (Q7 open) or employees (403)

Synthetic data only. The generated corpus lives at the generator's default
location because /dev/seed reads it from REPO_ROOT, like the api container
does from its read-only mount.
"""

from __future__ import annotations

import json
import os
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
from data.synthetic.generate import DEFAULT_OUT, generate  # noqa: E402
from fastapi.testclient import TestClient  # noqa: E402
from sqlalchemy import create_engine, text  # noqa: E402

from hr_assistant.api.app import create_app  # noqa: E402
from hr_assistant.core.settings import Settings  # noqa: E402
from hr_assistant.features.alerts.service import recompute_alerts  # noqa: E402
from hr_assistant.platform.llm.adapter import LLMAdapter  # noqa: E402

DB_URL = os.environ.get(
    "DATABASE_URL", "postgresql://hr_assistant:hr_assistant_dev@localhost:5432/hr_assistant"
)
ROOT = Path(__file__).parents[3]
DEV = Settings(environment="dev", _env_file=None)  # type: ignore[call-arg]

DEMO_ACCOUNTS = (
    ("کاربر", "employee"),
    ("مدیر", "manager"),
    ("منابع انسانی", "hr"),
    ("مدیرعامل", "ceo"),
)


def _db_reachable(url: str) -> bool:
    try:
        create_engine(url, connect_args={"connect_timeout": 3}).connect().close()
        return True
    except Exception:
        return False


pytestmark = pytest.mark.skipif(not _db_reachable(DB_URL), reason="compose Postgres not reachable")


@pytest.fixture(scope="module")
def migrated_engine():
    cfg = alembic_config.Config(str(ROOT / "backend" / "alembic.ini"))
    cfg.set_main_option("script_location", str(ROOT / "backend" / "migrations"))
    alembic_command.upgrade(cfg, "head")
    yield create_engine(DB_URL)


@pytest.fixture(scope="module")
def people(migrated_engine) -> list[dict]:
    if not (DEFAULT_OUT / "people.json").exists():
        generate(out_dir=DEFAULT_OUT)
    return json.loads((DEFAULT_OUT / "people.json").read_text(encoding="utf-8"))


@pytest.fixture(scope="module")
def client(migrated_engine) -> TestClient:
    # a fresh checkout has no generated corpus yet (CI) - every test in this
    # module drives /dev/seed or /dev/reset, which read it from the repo root
    if not (DEFAULT_OUT / "people.json").exists():
        generate(out_dir=DEFAULT_OUT)
    return TestClient(create_app(DEV))


def _reset(client: TestClient) -> dict:
    resp = client.post("/dev/reset")
    assert resp.status_code == 200, resp.text
    return resp.json()


def _login(client: TestClient, username: str) -> dict:
    resp = client.post("/api/v1/auth/login", json={"username": username, "password": "تست"})
    assert resp.status_code == 200, resp.text
    return {"Authorization": f"Bearer {resp.json()['access_token']}"}


def _upload_v2(client: TestClient, headers: dict) -> None:
    """The "HR uploads v2" beat through the review-before-register flow."""
    docx = DEFAULT_OUT / "policies" / "doc-leave-v2.docx"
    with docx.open("rb") as fh:
        preview = client.post(
            "/api/v1/qa/documents/preview",
            files={"file": ("doc-leave-v2.docx", fh, "application/octet-stream")},
            headers=headers,
        )
    assert preview.status_code == 200, preview.text
    confirmed = client.post(
        "/api/v1/qa/documents/confirm",
        json={"draft_id": preview.json()["draft_id"]},
        headers=headers,
    )
    assert confirmed.status_code == 200, confirmed.text


def _status_by_version(client: TestClient, headers: dict) -> dict[tuple[str, str], str]:
    docs = client.get("/api/v1/qa/documents", headers=headers).json()["documents"]
    return {(d["doc_id"], d["version"]): d["status"] for d in docs}


# --- AT-DEMO-SEED-01 ------------------------------------------------------------


def test_dev_reset_rebuilds_whole_demo_dataset(client) -> None:
    body = _reset(client)
    assert body["reset"] is True
    assert body["seeded_people"] >= 8
    assert body["demo_users_created"] == len(DEMO_ACCOUNTS)
    assert body["policies_ingested"] >= 3, "v1 of every synthetic policy document"
    # the cascade removed app_user: every demo account must log in right after
    for username, role in DEMO_ACCOUNTS:
        resp = client.post("/api/v1/auth/login", json={"username": username, "password": "تست"})
        assert resp.status_code == 200, resp.text
        assert resp.json()["role"] == role


# --- AT-DEMO-SEED-02 ------------------------------------------------------------


def test_reseed_never_resurrects_superseded_version(client) -> None:
    _reset(client)
    hr = _login(client, "منابع انسانی")
    before = _status_by_version(client, hr)
    assert before and {version for _, version in before} == {"v1"}
    assert set(before.values()) == {"active"}

    _upload_v2(client, hr)
    after_upload = _status_by_version(client, hr)
    assert after_upload[("doc-leave", "v2")] == "active"
    assert after_upload[("doc-leave", "v1")] == "superseded"

    reseed = client.post("/dev/seed")
    assert reseed.status_code == 200, reseed.text
    assert reseed.json()["policies_ingested"] == 0, (
        "knowledge base is not empty: nothing re-ingested"
    )
    assert _status_by_version(client, hr) == after_upload


# --- AT-DEMO-SEED-03 ------------------------------------------------------------


def test_seeded_corpus_keeps_category_and_embed_provenance(client, migrated_engine) -> None:
    """Access to the knowledge base is decided per document category, and
    retrieval refuses a knowledge base that mixes embedding models - both only
    hold if the seeded rows carry the real values."""
    _reset(client)
    hr = _login(client, "منابع انسانی")
    docs = client.get("/api/v1/qa/documents", headers=hr).json()["documents"]
    category = {d["doc_id"]: d["category"] for d in docs}
    assert category["doc-labor-leave"] == "labor_ministry"
    assert category["doc-labor-hours"] == "labor_ministry"
    assert category["doc-leave"] == "company_policy"

    with migrated_engine.connect() as conn:
        models = conn.execute(text("SELECT DISTINCT embed_model FROM chunk")).scalars().all()
    assert models == ["mock"], "every chunk names the model that embedded it"


def test_upload_keeps_the_chosen_category(client) -> None:
    """The category HR picks in the upload form reaches the document row (it
    used to be validated - and then dropped on the way to the database)."""
    _reset(client)
    hr = _login(client, "منابع انسانی")
    docx = DEFAULT_OUT / "policies" / "doc-leave-v2.docx"
    with docx.open("rb") as fh:
        resp = client.post(
            "/api/v1/qa/documents",
            params={"category": "labor_ministry"},
            files={"file": ("doc-leave-v2.docx", fh, "application/octet-stream")},
            headers=hr,
        )
    assert resp.status_code == 200, resp.text
    docs = client.get("/api/v1/qa/documents", headers=hr).json()["documents"]
    category = {(d["doc_id"], d["version"]): d["category"] for d in docs}
    assert category[("doc-leave", "v2")] == "labor_ministry"
    assert category[("doc-leave", "v1")] == "company_policy"


def test_reset_refuses_before_truncating_when_the_dataset_is_missing(client, monkeypatch) -> None:
    """/dev/reset truncates first. With no generated corpus it must refuse
    with a 503 that names the command to run - not a 500, and not an empty
    database."""
    from hr_assistant.api import dev_routes

    _reset(client)  # a populated database, worth protecting
    monkeypatch.setattr(dev_routes, "GENERATED_DIR", Path("no-such-generated-dir"))
    resp = client.post("/dev/reset")
    assert resp.status_code == 503, resp.text
    assert "data.synthetic.generate" in resp.json()["detail"]["detail"]
    monkeypatch.undo()
    # nothing was truncated: the demo accounts are still there
    login = client.post("/api/v1/auth/login", json={"username": "کاربر", "password": "تست"})
    assert login.status_code == 200, login.text


# --- AT-ALERT-NAME-01 -----------------------------------------------------------


def test_alerts_name_the_person_only_for_detail_roles(client, migrated_engine, people) -> None:
    _reset(client)
    result = recompute_alerts(
        engine=migrated_engine,
        adapter=LLMAdapter(provider="fake"),
        generated_dir=DEFAULT_OUT,
    )
    assert result["created_alerts"] >= 1, "synthetic timelines must produce alerts"

    all_names = {p["display_name"] for p in people}
    team_names = {p["display_name"] for p in people if p["manager_internal_id"] == "mgr"}

    hr_alerts = client.get("/api/v1/alerts", headers=_login(client, "منابع انسانی")).json()[
        "alerts"
    ]
    hr_names = {a["display_name"] for a in hr_alerts}
    assert None not in hr_names, "HR may see alert details: every alert names its person"
    assert hr_names <= all_names

    manager_alerts = client.get("/api/v1/alerts", headers=_login(client, "مدیر")).json()["alerts"]
    assert manager_alerts, "P-TALK's alert belongs to the demo manager's team"
    assert {a["display_name"] for a in manager_alerts} <= team_names

    # Q7 (CEO alert-detail granularity) is open: the CEO sees every alert, unnamed
    ceo_alerts = client.get("/api/v1/alerts", headers=_login(client, "مدیرعامل")).json()["alerts"]
    assert len(ceo_alerts) == len(hr_alerts)
    assert {a["display_name"] for a in ceo_alerts} == {None}

    employee = client.get("/api/v1/alerts", headers=_login(client, "کاربر"))
    assert employee.status_code == 403
