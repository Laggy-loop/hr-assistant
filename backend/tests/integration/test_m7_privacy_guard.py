"""M7: the LLM privacy scan guards REAL traffic (AGENTS.md hard rule 6,
AT-LLM-01). Until M7 the adapter's IdentityRegistry was only ever filled by
tests, so a colleague's name typed into a question could reach a model.

- AT-PRIVACY-01: a question containing a known display name is refused BEFORE
  any model call — reason `person_name`, «نمی‌دانم», escalated, and no payload
  recorded for the model carries the name
- AT-PRIVACY-02: a name that still reaches the adapter (e.g. inside retrieved
  context) surfaces as the typed 422 problem, never a bare 500
- AT-PRIVACY-03: register_identities loads every person_identity row
"""

from __future__ import annotations

import json
import os
from pathlib import Path

os.environ.setdefault("EMBED_PROVIDER", "mock")
os.environ.setdefault("LLM_PROVIDER", "fake")
os.environ.setdefault(
    "CONFIG_DIR",
    str(Path(__file__).resolve().parents[3] / "config-test"),
)

import pytest  # noqa: E402
from alembic import command as alembic_command  # noqa: E402
from alembic import config as alembic_config  # noqa: E402
from data.synthetic.generate import DEFAULT_OUT, generate  # noqa: E402
from fastapi.testclient import TestClient  # noqa: E402
from sqlalchemy import create_engine  # noqa: E402

from hr_assistant.api.app import create_app  # noqa: E402
from hr_assistant.core.ids import pseudonymize  # noqa: E402
from hr_assistant.core.settings import Settings  # noqa: E402
from hr_assistant.features.qa.adapters.embeddings import get_embedding_provider  # noqa: E402
from hr_assistant.features.qa.graph import run_answer_graph  # noqa: E402
from hr_assistant.platform.llm.adapter import (  # noqa: E402
    LLMAdapter,
    PrivacyViolationError,
    get_llm_adapter,
    register_identities,
)
from hr_assistant.platform.llm.errors import LLMPrivacyViolation  # noqa: E402
from hr_assistant.platform.llm.recorder import clear as clear_recorder  # noqa: E402
from hr_assistant.platform.llm.recorder import get_recorded_payloads  # noqa: E402

DB_URL = os.environ.get(
    "DATABASE_URL", "postgresql://hr_assistant:hr_assistant_dev@localhost:5432/hr_assistant"
)
ROOT = Path(__file__).parents[3]
DEV = Settings(environment="dev", _env_file=None)  # type: ignore[call-arg]
LEAVE_Q = "سهمیه مرخصی استحقاقی سالانه چند روز است؟"


def _db_reachable(url: str) -> bool:
    try:
        create_engine(url, connect_args={"connect_timeout": 3}).connect().close()
        return True
    except Exception:
        return False


pytestmark = pytest.mark.skipif(not _db_reachable(DB_URL), reason="compose Postgres not reachable")


class _RefusingProvider:
    """Stands where a real provider is: refuses every call like the adapter's
    own privacy scan would when a display name is in the payload."""

    def chat(self, messages, schema=None):  # noqa: ANN001, ANN202
        raise PrivacyViolationError("outbound LLM payload contains registered display name(s)")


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
def client(migrated_engine, people) -> TestClient:
    """Dev app whose adapter has the privacy registry loaded the way the app
    lifespan does it (the fake provider keeps the module offline)."""
    adapter = LLMAdapter(provider="fake")
    assert register_identities(adapter.registry, migrated_engine) == len(people)  # AT-PRIVACY-03
    app = create_app(DEV)
    app.dependency_overrides[get_llm_adapter] = lambda: adapter
    http = TestClient(app)
    assert http.post("/dev/reset").status_code == 200  # people + policy corpus at v1
    return http


def _employee_headers(client: TestClient) -> dict:
    resp = client.post("/api/v1/auth/login", json={"username": "کاربر", "password": "تست"})
    assert resp.status_code == 200, resp.text
    return {"Authorization": f"Bearer {resp.json()['access_token']}"}


def test_question_with_a_display_name_never_reaches_the_model(client, people) -> None:
    name = next(p["display_name"] for p in people if p["internal_id"] == "talk")
    clear_recorder()
    resp = client.post(
        "/api/v1/qa/chat",
        headers=_employee_headers(client),
        json={"question": f"آیین‌نامه مرخصی درباره‌ی {name} چه می‌گوید؟"},
    )
    assert resp.status_code == 200, resp.text
    body = resp.json()
    assert body["answer"]["status"] == "unknown"
    assert body["answer"]["citations"] == []
    assert body["meta"]["reason"] == "person_name"
    assert body["answer"]["escalation_id"], "the refusal is escalated like every unknown"
    recorded = json.dumps(get_recorded_payloads(), ensure_ascii=False)
    assert name not in recorded, "no model payload may carry a display name"


def test_question_without_names_still_answered(client) -> None:
    """The guard must not over-block: the ordinary demo question is unaffected."""
    clear_recorder()
    resp = client.post(
        "/api/v1/qa/chat",
        headers=_employee_headers(client),
        json={"question": LEAVE_Q},
    )
    assert resp.status_code == 200, resp.text
    assert resp.json()["meta"]["reason"] != "person_name"


def test_name_reaching_the_adapter_is_a_typed_problem(migrated_engine) -> None:
    """Last line of defence: PrivacyViolationError inside generate maps to
    LLMPrivacyViolation (422, Persian title) instead of a bare 500."""
    with pytest.raises(LLMPrivacyViolation) as excinfo:
        run_answer_graph(
            question=LEAVE_Q,
            asker_pid=pseudonymize("intro"),
            engine=migrated_engine,
            adapter=LLMAdapter(provider_instance=_RefusingProvider()),
            embedder=get_embedding_provider(),
            thread_id="qa-test-privacy-violation",
        )
    assert excinfo.value.status == 422
    assert excinfo.value.code == "llm_privacy_violation"
    assert excinfo.value.title  # the Persian problem title
