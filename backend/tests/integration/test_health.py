"""M0 smoke test: the app boots and /health responds.

No database involved — this stays green before Postgres exists (M1 adds real schema tests).
"""

from fastapi.testclient import TestClient

from hr_assistant.api.app import create_app


def test_health_returns_ok() -> None:
    client = TestClient(create_app())
    resp = client.get("/health")
    assert resp.status_code == 200
    body = resp.json()
    assert body["status"] == "ok"


def test_app_has_openapi() -> None:
    client = TestClient(create_app())
    resp = client.get("/openapi.json")
    assert resp.status_code == 200
