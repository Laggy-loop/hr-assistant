"""LLM adapter tests — AT-LLM-01 (BUILD-SPEC FR-16).

Core assertion: no `display_name` ever appears in any outbound LLM payload.
The adapter enforces this with the IdentityRegistry scan; the mock provider
records payloads so tests can also verify what was actually handed over.
"""

import json

import pytest

from hr_assistant.platform.llm.adapter import LLMAdapter, PrivacyViolationError
from hr_assistant.platform.llm.providers.fake import FAKE_EMBED_DIM


def make_adapter() -> tuple[LLMAdapter, dict]:
    adapter = LLMAdapter(provider="fake")
    # Real names registered as person_identity would be.
    adapter.registry.register("p-aaa111", "سارا محمودی")
    adapter.registry.register("p-bbb222", "امیر رستمی")
    return adapter, {"p-aaa111": "سارا محمودی", "p-bbb222": "امیر رستمی"}


def test_outbound_payload_with_display_name_is_rejected() -> None:
    adapter, _ = make_adapter()
    messages = [
        {"role": "system", "content": "Answer in Persian from the provided chunks."},
        {"role": "user", "content": "سارا محمودی چند روز مرخصی دارد؟"},
    ]
    with pytest.raises(PrivacyViolationError):
        adapter.chat(messages)
    assert adapter._provider.recorded == []  # nothing left the process


def test_pid_only_payload_passes_and_is_recorded() -> None:
    adapter, names = make_adapter()
    messages = [
        {"role": "system", "content": "Answer in Persian."},
        {"role": "user", "content": "person p-aaa111 asks: how much leave remains?"},
    ]
    reply = adapter.chat(messages)
    assert reply == "mock-response"
    assert len(adapter._provider.recorded) == 1
    sent = json.dumps(adapter._provider.recorded[0], ensure_ascii=False)
    for name in names.values():
        assert name not in sent  # AT-LLM-01
    assert "p-aaa111" in sent


def test_embed_path_is_scanned_too() -> None:
    adapter, _ = make_adapter()
    with pytest.raises(PrivacyViolationError):
        adapter.embed(["سارا محمودی profile text"])


def test_embed_deterministic() -> None:
    adapter, _ = make_adapter()
    v1 = adapter.embed(["ماده ۳ مرخصی استحقاقی"])
    v2 = adapter.embed(["ماده ۳ مرخصی استحقاقی"])
    assert v1 == v2
    assert len(v1[0]) == FAKE_EMBED_DIM


def test_schema_reaches_provider() -> None:
    adapter, _ = make_adapter()
    schema = {"type": "object", "properties": {"status": {"type": "string"}}}
    out = adapter.chat([{"role": "user", "content": "use schema"}], schema=schema)
    assert json.loads(out)["status"] == "mock"
    assert adapter._provider.recorded[0]["schema"] == schema


def test_unknown_provider_raises() -> None:
    with pytest.raises(ValueError, match="unknown LLM provider"):
        LLMAdapter(provider="nonexistent")  # type: ignore[arg-type]


def test_anthropic_without_model_env_raises(monkeypatch) -> None:
    monkeypatch.setenv("ANTHROPIC_MODEL", "")
    with pytest.raises(ValueError, match="ANTHROPIC_MODEL"):
        LLMAdapter(provider="anthropic")


def test_provider_default_is_fake_in_test_env(monkeypatch) -> None:
    # SRS v0.2.2 AT-LLM-02: an empty LLM_PROVIDER is no longer silently
    # "anthropic" — in the test env it resolves to the deterministic fake;
    # outside it a startup error names the variable (see test_llm_srs.py).
    import hr_assistant.core.settings as core_settings
    from hr_assistant.platform.llm.adapter import LLMSettings

    monkeypatch.delenv("LLM_PROVIDER", raising=False)

    class _Env:
        environment = "test"

    monkeypatch.setattr(core_settings, "get_settings", lambda: _Env())
    settings = LLMSettings(_env_file=None)
    assert settings.llm_provider == "fake"
