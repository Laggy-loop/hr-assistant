"""SRS v0.2.2 LLM-connection contract tests — AT-LLM-02..AT-LLM-06.

All provider behaviour is exercised through httpx.MockTransport (no network,
no real key). Env is pinned per test with monkeypatch; the adapter singleton
is reset before/after so tests never leak a cached client (FR-LLM-12).
"""

from __future__ import annotations

import json
from typing import Any

import httpx
import pytest

from hr_assistant.platform.llm.adapter import LLMAdapter, reset_llm_adapter
from hr_assistant.platform.llm.errors import (
    LLMAuthError,
    LLMModelNotFound,
    LLMQuotaExceeded,
)
from hr_assistant.platform.llm.providers.openai_compat import OpenAICompatProvider
from hr_assistant.platform.llm.settings import LLMSettings

REPLY_ENVELOPE = {
    "choices": [{"message": {"role": "assistant", "content": "ok"}}],
}


def _mock(handler: Any) -> httpx.MockTransport:
    return httpx.MockTransport(handler)


def _settings(**overrides: Any) -> LLMSettings:
    """LLMSettings without touching the developer's .env (deterministic tests)."""
    s = LLMSettings(_env_file=None)
    for key, value in overrides.items():
        setattr(s, key, value)
    return s


@pytest.fixture(autouse=True)
def _fresh_singleton():
    reset_llm_adapter()
    yield
    reset_llm_adapter()


# --- AT-LLM-02: empty/unknown provider fails at startup, naming the variable --


def test_at_llm_02_empty_provider_names_variable_outside_test_env(monkeypatch):
    import hr_assistant.core.settings as core_settings

    monkeypatch.setenv("LLM_PROVIDER", "")

    class _Env:
        environment = "pilot"

    monkeypatch.setattr(core_settings, "get_settings", lambda: _Env())
    with pytest.raises(ValueError, match="LLM_PROVIDER"):
        LLMSettings(_env_file=None)


def test_at_llm_02_unknown_provider_names_variable(monkeypatch):
    monkeypatch.setenv("LLM_PROVIDER", "gpt4-turbo")
    with pytest.raises(ValueError, match="LLM_PROVIDER"):
        LLMSettings(_env_file=None)


def test_at_llm_02_empty_provider_resolves_fake_in_test_env(monkeypatch):
    import hr_assistant.core.settings as core_settings

    monkeypatch.setenv("LLM_PROVIDER", "")

    class _Env:
        environment = "test"

    monkeypatch.setattr(core_settings, "get_settings", lambda: _Env())
    settings = LLMSettings(_env_file=None)
    assert settings.llm_provider == "fake"


# --- AT-LLM-03: auth failure maps to a typed 502 with a Persian title ----------


def test_at_llm_03_401_maps_to_typed_502_persian():
    def handler(request: httpx.Request) -> httpx.Response:
        return httpx.Response(401, json={"error": {"message": "bad key"}})

    provider = OpenAICompatProvider(
        base_url="https://relay.example/api/openai/v1",
        model="code/gpt-6-luna",
        api_key="sk-test",
        transport=_mock(handler),
        settings=_settings(llm_retry_backoff_s=0.0),
    )
    with pytest.raises(LLMAuthError) as exc_info:
        provider.chat([{"role": "user", "content": "ping"}])
    assert exc_info.value.status == 502
    assert exc_info.value.code == "llm_auth"
    assert exc_info.value.title  # Persian title from core/i18n


def test_at_llm_03_unknown_model_404_not_retried():
    calls = {"n": 0}

    def handler(request: httpx.Request) -> httpx.Response:
        calls["n"] += 1
        return httpx.Response(404, json={"error": {"message": "no such model"}})

    provider = OpenAICompatProvider(
        base_url="https://relay.example/api/openai/v1",
        model="code/gpt-6-luna",
        api_key="sk-test",
        transport=_mock(handler),
        settings=_settings(llm_retry_backoff_s=0.0, llm_max_retries=3),
    )
    with pytest.raises(LLMModelNotFound):
        provider.chat([{"role": "user", "content": "ping"}])
    assert calls["n"] == 1  # never retried on 404


def test_402_insufficient_credit_is_a_quota_problem_not_bad_output():
    """A relay out of credit answers 402. That is an account problem: it must
    not be reported as an unreadable model answer, and retrying cannot help."""
    calls = {"n": 0}

    def handler(request: httpx.Request) -> httpx.Response:
        calls["n"] += 1
        return httpx.Response(
            402,
            json={"error": {"message": "Insufficient credits", "code": "INSUFFICIENT_CREDITS"}},
        )

    provider = OpenAICompatProvider(
        base_url="https://relay.example/api/openai/v1",
        model="code/gpt-6-luna",
        api_key="sk-test",
        transport=_mock(handler),
        settings=_settings(llm_retry_backoff_s=0.0, llm_max_retries=3),
    )
    with pytest.raises(LLMQuotaExceeded) as exc_info:
        provider.chat([{"role": "user", "content": "ping"}])
    assert calls["n"] == 1
    assert exc_info.value.code == "llm_quota_exceeded"
    assert exc_info.value.status == 503
    assert exc_info.value.title  # Persian: the account has no credit


def test_429_insufficient_quota_is_not_a_rate_limit():
    def handler(request: httpx.Request) -> httpx.Response:
        return httpx.Response(
            429,
            json={"error": {"message": "quota exceeded", "code": "insufficient_quota"}},
        )

    provider = OpenAICompatProvider(
        base_url="https://relay.example/api/openai/v1",
        model="code/gpt-6-luna",
        api_key="sk-test",
        transport=_mock(handler),
        settings=_settings(llm_retry_backoff_s=0.0, llm_max_retries=1),
    )
    with pytest.raises(LLMQuotaExceeded):
        provider.chat([{"role": "user", "content": "ping"}])


# --- AT-LLM-04: 429 twice then 200 -> answered after exactly 3 calls ----------


def test_at_llm_04_rate_limited_twice_then_success():
    calls = {"n": 0}

    def handler(request: httpx.Request) -> httpx.Response:
        calls["n"] += 1
        if calls["n"] <= 2:
            return httpx.Response(429, json={"error": {"message": "slow down"}})
        return httpx.Response(200, json=REPLY_ENVELOPE)

    provider = OpenAICompatProvider(
        base_url="https://relay.example/api/openai/v1",
        model="code/gpt-6-luna",
        api_key="sk-test",
        transport=_mock(handler),
        settings=_settings(llm_retry_backoff_s=0.0),
    )
    assert provider.chat([{"role": "user", "content": "ping"}]) == "ok"
    assert calls["n"] == 3


def test_at_llm_04_5xx_retried_then_typed_error():
    calls = {"n": 0}

    def handler(request: httpx.Request) -> httpx.Response:
        calls["n"] += 1
        return httpx.Response(503, json={"error": {"message": "overloaded"}})

    provider = OpenAICompatProvider(
        base_url="https://relay.example/api/openai/v1",
        model="code/gpt-6-luna",
        api_key="sk-test",
        transport=_mock(handler),
        settings=_settings(llm_retry_backoff_s=0.0, llm_max_retries=2),
    )
    from hr_assistant.platform.llm.errors import LLMUnavailable

    with pytest.raises(LLMUnavailable):
        provider.chat([{"role": "user", "content": "ping"}])
    assert calls["n"] == 3  # initial + 2 retries


# --- AT-LLM-05: rejected response_format falls back; mode is cached -----------


def test_at_llm_05_response_format_rejected_falls_back_and_caches():
    calls: list[dict] = []

    def handler(request: httpx.Request) -> httpx.Response:
        body = json.loads(request.content.decode("utf-8"))
        calls.append(body)
        if body.get("response_format"):
            return httpx.Response(400, json={"error": {"message": "response_format not supported"}})
        return httpx.Response(
            200,
            json={
                "choices": [{"message": {"role": "assistant", "content": '{"status": "answered"}'}}]
            },
        )

    provider = OpenAICompatProvider(
        base_url="https://relay.example/api/openai/v1",
        model="code/gpt-6-luna",
        api_key="sk-test",
        transport=_mock(handler),
        settings=_settings(llm_retry_backoff_s=0.0),
    )
    schema = {"type": "object", "properties": {"status": {"type": "string"}}}
    assert provider.chat([{"role": "user", "content": "ping"}], schema=schema) == (
        '{"status": "answered"}'
    )
    # json_schema (400) -> json_object (400) -> prompt (200): fallback ladder ran
    assert [bool(c.get("response_format")) for c in calls] == [True, True, False]
    # learned mode = prompt: the NEXT call sends no response_format at all
    calls.clear()
    provider.chat([{"role": "user", "content": "again"}], schema=schema)
    assert len(calls) == 1 and not calls[0].get("response_format")


# --- AT-LLM-06: exactly one system message, first in the outbound payload -----

JSON_ENVELOPE = {
    "choices": [{"message": {"role": "assistant", "content": '{"ok": true}'}}],
}


def _capture_handler(captured: dict):
    def handler(request: httpx.Request) -> httpx.Response:
        captured["body"] = json.loads(request.content.decode("utf-8"))
        return httpx.Response(200, json=JSON_ENVELOPE)

    return handler


def test_at_llm_06_schema_instruction_merged_into_first_system():
    captured: dict = {}
    provider = OpenAICompatProvider(
        base_url="https://relay.example/api/openai/v1",
        model="code/gpt-6-luna",
        api_key="sk-test",
        transport=_mock(_capture_handler(captured)),
        settings=_settings(llm_retry_backoff_s=0.0),
    )
    messages = [
        {"role": "system", "content": "base instructions"},
        {"role": "user", "content": "question"},
    ]
    provider.chat(messages, schema={"type": "object"})
    outbound = captured["body"]["messages"]
    system_msgs = [m for m in outbound if m["role"] == "system"]
    assert len(system_msgs) == 1
    assert outbound[0]["role"] == "system"
    assert "base instructions" in outbound[0]["content"]
    assert "json" in outbound[0]["content"].lower()


def test_at_llm_06_no_system_message_inserted_first():
    captured: dict = {}
    provider = OpenAICompatProvider(
        base_url="https://relay.example/api/openai/v1",
        model="code/gpt-6-luna",
        api_key="sk-test",
        transport=_mock(_capture_handler(captured)),
        settings=_settings(llm_retry_backoff_s=0.0),
    )
    provider.chat([{"role": "user", "content": "ping"}], schema={"type": "object"})
    outbound = captured["body"]["messages"]
    assert [m["role"] for m in outbound] == ["system", "user"]


# --- FR-LLM-12 / probe: adapter is a process singleton; probe never raises ----


def test_at_llm_03_qa_chat_returns_502_problem(monkeypatch):
    """AT-LLM-03 end-to-end wiring: provider 401 -> /qa/chat returns a 502
    problem with the Persian title — never «نمی‌دانم», never a bare 500."""
    from fastapi.testclient import TestClient

    import hr_assistant.features.qa.api as qa_api
    from hr_assistant.api.app import create_app
    from hr_assistant.platform.db.session import get_engine

    def _raise(*args, **kwargs):  # noqa: ANN002, ANN003
        raise LLMAuthError("HTTP 401: bad key")

    # FR-GRAPH-01 (M6.2): the API path runs run_answer_graph — patch THAT;
    # the error still propagates through the same AppError -> problem mapping.
    monkeypatch.setattr(qa_api, "run_answer_graph", _raise)
    from hr_assistant.platform.auth import AuthUser, get_auth_user

    app = create_app()
    app.dependency_overrides[get_engine] = lambda: None
    app.dependency_overrides[get_auth_user] = lambda: AuthUser(pid="p-wiring", role="employee")
    with TestClient(app) as client:
        resp = client.post("/api/v1/qa/chat", json={"question": "سهمیه مرخصی چند روز است؟"})
    assert resp.status_code == 502
    problem = resp.json()["detail"]  # HTTPException wraps the problem-details
    assert problem["title"] == LLMAuthError.title
    assert problem["code"] == "llm_auth"


def test_adapter_singleton_returns_same_instance():
    import os

    os.environ.setdefault("LLM_PROVIDER", "fake")
    from hr_assistant.platform.llm.adapter import get_llm_adapter

    assert get_llm_adapter() is get_llm_adapter()


def test_probe_llm_reports_failure_without_raising():
    def handler(request: httpx.Request) -> httpx.Response:
        return httpx.Response(401, json={"error": {"message": "bad key"}})

    provider = OpenAICompatProvider(
        base_url="https://relay.example/api/openai/v1",
        model="code/gpt-6-luna",
        api_key="sk-test",
        transport=_mock(handler),
        settings=_settings(llm_retry_backoff_s=0.0),
    )
    adapter = LLMAdapter(provider_instance=provider)
    from hr_assistant.platform.llm.adapter import probe_llm

    result = probe_llm(adapter)
    assert result["ok"] is False
    assert result["error"]
    assert result["model"] == "code/gpt-6-luna"
