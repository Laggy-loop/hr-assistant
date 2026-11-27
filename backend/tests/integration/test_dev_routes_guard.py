"""AT-ENV-01 (PLATFORM-STANDARDS §5.1): /dev/* routes are 404 in pilot and
available in dev. Also covers /api/v1/meta feature-flag behavior (§2.1)."""

from __future__ import annotations

from fastapi.testclient import TestClient

from hr_assistant.api.app import create_app
from hr_assistant.core.settings import Settings

# FR-AUTH-05: pilot needs a REAL secret; AT-ENV-01 is about dev routes,
# so give this Settings a strong one.
PILOT = Settings(environment="pilot", jwt_secret="p" * 40, _env_file=None)  # type: ignore[call-arg]
DEV = Settings(environment="dev", _env_file=None)  # type: ignore[call-arg]


def test_pilot_refuses_dev_routes() -> None:
    app = create_app(PILOT)
    client = TestClient(app)
    for path in (
        "/dev/seed",
        "/dev/reset",
        "/dev/clock/advance",
        "/dev/impersonate",
        "/dev/llm-payloads",
        "/dev/retrieval-trace/x",
        "/dev/eval/run",
    ):
        resp = (
            client.post(path)
            if path not in ("/dev/llm-payloads", "/dev/retrieval-trace/x")
            else client.get(path)
        )
        assert resp.status_code == 404, (
            f"{path} must be 404 in pilot (AT-ENV-01), got {resp.status_code}"
        )


def test_dev_routes_available_in_dev() -> None:
    client = TestClient(create_app(DEV))
    resp = client.get("/dev/llm-payloads")
    assert resp.status_code == 200 and "payloads" in resp.json()


def test_meta_reports_enabled_features() -> None:
    client = TestClient(create_app(PILOT))
    meta = client.get("/api/v1/meta").json()
    assert meta["env"] == "pilot"
    # qa always on in the prototype; alerts enabled since M4 (config/flags.yaml)
    assert meta["enabled_features"] == ["qa", "alerts"]
    assert "version" in meta and "env" in meta
