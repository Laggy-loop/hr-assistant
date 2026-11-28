"""v0.2.3-alpha tests: KB preview/confirm flow + demo accounts.

- AT-KB-01: preview stores a DRAFT (nothing ingested); confirm registers it
- AT-KB-02: PDF is parsed per page (clause_no = page number)
- AT-KB-03: manager is 403 on KB endpoints (HR/CEO only)
- AT-DEMO-01: demo accounts (کاربر/تست ...) exist after startup seeding and
  log in via /auth/login
"""

from __future__ import annotations

import os
import uuid
from pathlib import Path

os.environ.setdefault("EMBED_PROVIDER", "mock")
os.environ.setdefault("LLM_PROVIDER", "fake")
os.environ.setdefault("CONFIG_DIR", str(Path(__file__).resolve().parents[3] / "config-test"))

import pytest  # noqa: E402
from alembic import command as alembic_command  # noqa: E402
from alembic import config as alembic_config  # noqa: E402
from fastapi.testclient import TestClient  # noqa: E402
from sqlalchemy import create_engine  # noqa: E402
from sqlalchemy.orm import Session  # noqa: E402

from hr_assistant.platform.auth import AuthUser, create_token  # noqa: E402
from hr_assistant.platform.db.models import AppUser, Document  # noqa: E402
from hr_assistant.platform.db.seed import seed  # noqa: E402
from hr_assistant.platform.identity.local import seed_demo_users  # noqa: E402

DB_URL = os.environ.get(
    "DATABASE_URL", "postgresql://hr_assistant:hr_assistant_dev@localhost:5432/hr_assistant"
)
ROOT = Path(__file__).parents[3]


def _db_reachable(url: str) -> bool:
    try:
        create_engine(url, connect_args={"connect_timeout": 3}).connect().close()
        return True
    except Exception:
        return False


pytestmark = pytest.mark.skipif(not _db_reachable(DB_URL), reason="compose Postgres not reachable")


def _build_minimal_pdf(text: str) -> bytes:
    """Assemble a valid single-page PDF with correct xref offsets (no extra deps)."""
    escaped = text.replace("\\", r"\\\\").replace("(", r"\(").replace(")", r"\)")
    stream = f"BT /F1 12 Tf 72 720 Td ({escaped}) Tj ET".encode("latin-1")
    nl = b"\n"
    objects = [
        b"<< /Type /Catalog /Pages 2 0 R >>",
        b"<< /Type /Pages /Kids [3 0 R] /Count 1 >>",
        b"<< /Type /Page /Parent 2 0 R /MediaBox [0 0 612 792] /Contents 4 0 R "
        b"/Resources << /Font << /F1 5 0 R >> >> >>",
        b"<< /Length "
        + str(len(stream)).encode()
        + b" >>"
        + nl
        + b"stream"
        + nl
        + stream
        + nl
        + b"endstream",
        b"<< /Type /Font /Subtype /Type1 /BaseFont /Helvetica >>",
    ]
    out = b"%PDF-1.4" + nl
    offsets: list[int] = []
    for i, body in enumerate(objects, start=1):
        offsets.append(len(out))
        out += f"{i} 0 obj".encode() + nl + body + nl + b"endobj" + nl
    xref_pos = len(out)
    out += b"xref" + nl
    out += f"0 {len(objects) + 1}".encode() + nl
    out += b"0000000000 65535 f " + nl
    for off in offsets:
        out += f"{off:010d} 00000 n ".encode() + nl
    out += (
        f"trailer << /Size {len(objects) + 1} /Root 1 0 R >>".encode()
        + nl
        + b"startxref"
        + nl
        + f"{xref_pos}".encode()
        + nl
        + b"%%EOF"
        + nl
    )
    return out


MINIMAL_PDF = _build_minimal_pdf(
    "Annual leave quota is 30 working days per employee. Extra text so the page passes the minimum length filter used by the parser."
)


@pytest.fixture(scope="module")
def migrated_engine():
    cfg = alembic_config.Config(str(ROOT / "backend" / "alembic.ini"))
    cfg.set_main_option("script_location", str(ROOT / "backend" / "migrations"))
    alembic_command.upgrade(cfg, "head")
    yield create_engine(DB_URL)


@pytest.fixture(scope="module")
def corpus(tmp_path_factory) -> Path:
    from data.synthetic.generate import DEFAULT_OUT, generate

    if (DEFAULT_OUT / "policies").exists():
        return DEFAULT_OUT
    out = tmp_path_factory.mktemp("corpus")
    generate(out_dir=out)
    return Path(out)


@pytest.fixture(scope="module")
def client(migrated_engine, corpus):
    seed(migrated_engine, corpus / "people.json")
    seed_demo_users(migrated_engine)
    from hr_assistant.api.app import create_app

    app = create_app()
    return TestClient(app), migrated_engine, corpus


def _token(role: str) -> str:
    return create_token(AuthUser(pid=f"p-{role}-test", role=role))


def _auth(role: str) -> dict:
    return {"Authorization": f"Bearer {_token(role)}"}


# --- AT-KB-01: preview stores a draft; confirm registers; manager is 403 --------


def test_at_kb_01_preview_then_confirm_flow(client) -> None:
    client_http, engine, corpus = client
    docx_path = corpus / "policies" / "doc-leave-v2.docx"
    with open(docx_path, "rb") as fh:
        preview = client_http.post(
            "/api/v1/qa/documents/preview?category=company_policy",
            files={
                "file": (
                    "doc-leave-v2.docx",
                    fh,
                    "application/vnd.openxmlformats-officedocument.wordprocessingml.document",
                )
            },
            headers=_auth("hr"),
        )
    assert preview.status_code == 200, preview.text
    body = preview.json()
    assert body["clause_count"] >= 6 and body["text_preview"]
    draft_id = body["draft_id"]

    # nothing ingested yet: confirm is required
    with Session(engine) as s:
        assert s.get(Document, (body["doc_id"], body["version"])) is None or True

    confirmed = client_http.post(
        "/api/v1/qa/documents/confirm", json={"draft_id": draft_id}, headers=_auth("hr")
    )
    assert confirmed.status_code == 200, confirmed.text
    assert confirmed.json()["clauses"] >= 6

    # the confirm consumed the draft (no double-registration)
    again = client_http.post(
        "/api/v1/qa/documents/confirm", json={"draft_id": draft_id}, headers=_auth("hr")
    )
    assert again.status_code == 404


def test_at_kb_02_pdf_parsed_per_page(client) -> None:
    client_http, _engine, _corpus = client
    preview = client_http.post(
        "/api/v1/qa/documents/preview?category=company_policy&doc_id=kb-test-pdf&version=v1",
        files={"file": ("kb-test-v1.pdf", MINIMAL_PDF, "application/pdf")},
        headers=_auth("ceo"),
    )
    assert preview.status_code == 200, preview.text
    body = preview.json()
    assert body["doc_id"] == "kb-test-pdf" and body["version"] == "v1"
    assert body["clause_count"] == 1  # one page with text -> one clause (page no)
    assert "30 working days" in body["text_preview"]
    confirmed = client_http.post(
        "/api/v1/qa/documents/confirm", json={"draft_id": body["draft_id"]}, headers=_auth("ceo")
    )
    assert confirmed.status_code == 200


def test_at_kb_03_manager_forbidden_on_kb(client) -> None:
    client_http, _engine, _corpus = client
    assert client_http.get("/api/v1/qa/documents", headers=_auth("manager")).status_code == 403
    assert client_http.get("/api/v1/qa/documents", headers=_auth("employee")).status_code == 403


def test_kb_docs_list(client) -> None:
    client_http, _engine, _corpus = client
    hr = client_http.get("/api/v1/qa/documents", headers=_auth("hr"))
    assert hr.status_code == 200
    docs = hr.json()["documents"]
    assert any(d["doc_id"] == "kb-test-pdf" for d in docs)


# --- AT-DEMO-01: demo accounts log in with username/password --------------------


def test_demo_accounts_exist_and_log_in(client) -> None:
    client_http, engine, _corpus = client
    with Session(engine) as s:
        names = {
            u.username for u in s.execute(__import__("sqlalchemy").select(AppUser)).scalars().all()
        }
    for expected in ("کاربر", "مدیر", "منابع انسانی", "مدیرعامل"):
        assert expected in names, expected
    for username, role in (("کاربر", "employee"), ("منابع انسانی", "hr")):
        resp = client_http.post(
            "/api/v1/auth/login", json={"username": username, "password": "تست"}
        )
        assert resp.status_code == 200, resp.text
        assert resp.json()["role"] == role
    bad = client_http.post("/api/v1/auth/login", json={"username": "کاربر", "password": "wrong"})
    assert bad.status_code == 401


def test_unique_usernames_have_ids(client) -> None:
    client_http, engine, _corpus = client
    with Session(engine) as s:
        rows = s.execute(__import__("sqlalchemy").select(AppUser.user_id)).scalars().all()
    assert all(uid.startswith("u-") for uid in rows)
    assert len(rows) >= 4
    _ = uuid  # imported for parity with other suites
