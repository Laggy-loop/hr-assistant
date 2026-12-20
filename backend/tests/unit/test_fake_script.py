"""Scripted fake provider (M7): canned replies for the offline e2e/demo stack.

The bare mock replies stay unchanged without a script (existing suites rely on
them); with a script the provider answers per question and call kind, and
"$echo" restates the best-matching context chunk. Every call is still recorded.
"""

from __future__ import annotations

import json
from pathlib import Path

import pytest

from hr_assistant.platform.llm.providers.fake import (
    ECHO,
    FakeProvider,
    call_kind,
    echo_answer,
    load_script,
)
from hr_assistant.platform.llm.recorder import clear as clear_recorder
from hr_assistant.platform.llm.recorder import get_recorded_payloads

LEAVE_Q = "سهمیه مرخصی استحقاقی سالانه چند روز است؟"
LEAVE_CHUNK = "سهمیه مرخصی استحقاقی سالانه برای هر همکار سی روز کاری است."
INSURANCE_CHUNK = "بیمه درمانی همکاران از ماه اول استخدام اعمال می‌شود."

SCOPE_SCHEMA = {"type": "object", "properties": {"in_scope": {}, "reason": {}}}
ANSWER_SCHEMA = {
    "type": "object",
    "properties": {"status": {}, "text_fa": {}, "claims": {"type": "array"}},
}
JUDGE_SCHEMA = {"type": "object", "properties": {"judgments": {"type": "array"}}}


def _user_block(question: str, *chunks: tuple[str, str]) -> str:
    context = "\n\n".join(
        f"[{cid}] (doc: doc-x, ماده 3, version: v1)\n{text}" for cid, text in chunks
    )
    return f"<question>\n{question}\n</question>\n\n<context>\n{context}\n</context>"


@pytest.fixture
def script_file(tmp_path: Path) -> Path:
    script = {
        "synthetic": True,
        "default": {
            "scope": {"in_scope": True, "reason": "scripted-default"},
            "answer": {"status": "unknown", "text_fa": "نمی‌دانم", "claims": []},
            "judge": {},
        },
        "questions": {
            LEAVE_Q: {"answer": ECHO},
            "سیاست دورکاری چند روز در هفته است؟": {
                "scope": {"in_scope": False, "reason": "not-covered-by-policy-corpus"}
            },
        },
    }
    path = tmp_path / "llm-script.json"
    path.write_text(json.dumps(script, ensure_ascii=False), encoding="utf-8")
    return path


@pytest.fixture(autouse=True)
def _clean_recorder():
    clear_recorder()
    yield
    clear_recorder()


# --- call kind -----------------------------------------------------------------


def test_call_kind_read_from_schema() -> None:
    assert call_kind(SCOPE_SCHEMA) == "scope"
    assert call_kind(ANSWER_SCHEMA) == "answer"
    assert call_kind(JUDGE_SCHEMA) == "judge"
    assert call_kind({"type": "object", "properties": {"explanation_fa": {}}}) == "explanation"
    assert call_kind({"type": "object", "properties": {"unrelated": {}}}) is None
    assert call_kind(None) is None


# --- without a script the mock replies are unchanged ----------------------------


def test_unscripted_replies_unchanged() -> None:
    provider = FakeProvider()
    assert provider.chat([{"role": "user", "content": "hi"}]) == "mock-response"
    assert json.loads(provider.chat([{"role": "user", "content": "hi"}], ANSWER_SCHEMA)) == {
        "status": "mock"
    }


# --- scripted scope / answer / judge --------------------------------------------


def test_scripted_scope_out_of_scope_leads_to_unknown_path(script_file: Path) -> None:
    provider = FakeProvider(script_path=str(script_file))
    out = provider.chat(
        [
            {
                "role": "user",
                "content": "Is the question in scope? <question>\nسیاست دورکاری چند روز در هفته است؟\n</question>",
            }
        ],
        SCOPE_SCHEMA,
    )
    assert json.loads(out) == {
        "in_scope": False,
        "reason": "not-covered-by-policy-corpus",
    }


def test_scripted_default_scope_is_in_scope(script_file: Path) -> None:
    provider = FakeProvider(script_path=str(script_file))
    data = json.loads(
        provider.chat(
            [{"role": "user", "content": f"<question>\n{LEAVE_Q}\n</question>"}], SCOPE_SCHEMA
        )
    )
    assert data["in_scope"] is True


def test_scripted_echo_restates_the_best_matching_chunk(script_file: Path) -> None:
    provider = FakeProvider(script_path=str(script_file))
    content = _user_block(
        LEAVE_Q, ("doc-insurance:v1:ماده-3", INSURANCE_CHUNK), ("doc-leave:v1:ماده-3", LEAVE_CHUNK)
    )
    data = json.loads(provider.chat([{"role": "user", "content": content}], ANSWER_SCHEMA))
    assert data["status"] == "answered"
    assert data["text_fa"] == LEAVE_CHUNK
    assert data["claims"] == [{"text_fa": LEAVE_CHUNK, "chunk_ids": ["doc-leave:v1:ماده-3"]}]


def test_scripted_default_answer_is_unknown(script_file: Path) -> None:
    provider = FakeProvider(script_path=str(script_file))
    content = _user_block("پرسش بی‌پاسخ", ("doc-leave:v1:ماده-3", LEAVE_CHUNK))
    data = json.loads(provider.chat([{"role": "user", "content": content}], ANSWER_SCHEMA))
    assert data["status"] == "unknown" and data["claims"] == []


def test_scripted_judge_without_question_uses_the_default(script_file: Path) -> None:
    provider = FakeProvider(script_path=str(script_file))
    content = f"<context>\n[doc-leave:v1:ماده-3] (doc: doc-x, ماده 3, version: v1)\n{LEAVE_CHUNK}\n</context>"
    assert json.loads(provider.chat([{"role": "user", "content": content}], JUDGE_SCHEMA)) == {}


def test_free_form_call_is_not_scripted(script_file: Path) -> None:
    provider = FakeProvider(script_path=str(script_file))
    assert provider.chat([{"role": "user", "content": "Reply with: ok"}]) == "mock-response"


def test_scripted_calls_are_recorded_like_any_other(script_file: Path) -> None:
    provider = FakeProvider(script_path=str(script_file))
    provider.chat(
        [{"role": "user", "content": f"<question>\n{LEAVE_Q}\n</question>"}], SCOPE_SCHEMA
    )
    assert len(get_recorded_payloads()) == 1
    assert get_recorded_payloads()[0]["schema"] == SCOPE_SCHEMA


# --- echo helper ----------------------------------------------------------------


def test_echo_without_context_is_unknown() -> None:
    assert echo_answer(LEAVE_Q, "")["status"] == "unknown"


def test_echo_on_ties_keeps_the_first_chunk() -> None:
    context = "\n\n".join(
        f"[doc:v1:ماده-{no}] (doc: doc-x, ماده {no}, version: v1)\n{LEAVE_CHUNK}" for no in (3, 4)
    )
    assert echo_answer(LEAVE_Q, context)["claims"][0]["chunk_ids"] == ["doc:v1:ماده-3"]


# --- fail fast on a bad script ---------------------------------------------------


def test_missing_script_file_fails_fast(tmp_path: Path) -> None:
    with pytest.raises(ValueError, match="LLM_FAKE_SCRIPT"):
        FakeProvider(script_path=str(tmp_path / "nope.json"))


def test_invalid_script_json_fails_fast(tmp_path: Path) -> None:
    bad = tmp_path / "bad.json"
    bad.write_text("{not json", encoding="utf-8")
    with pytest.raises(ValueError, match="not valid JSON"):
        load_script(str(bad))


def test_script_must_be_an_object(tmp_path: Path) -> None:
    bad = tmp_path / "list.json"
    bad.write_text("[]", encoding="utf-8")
    with pytest.raises(ValueError, match="JSON object"):
        load_script(str(bad))
