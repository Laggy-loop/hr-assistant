"""Deterministic fake provider (PLATFORM-STANDARDS §5.2: default in test/demo).

Records every outbound payload so tests can assert what would have been sent
to a real LLM (AT-LLM-01) and the Test Console can visualize it. Embeddings
are derived from a hash of the input so they are stable and reproducible
without network access.

Scripted mode (LLM_FAKE_SCRIPT=<path.json>, M7): the offline e2e/demo stack
must exercise the answered AND the unknown path without a live model, so the
provider can answer from canned JSON keyed by question. The kind of call is
read from the JSON schema (`in_scope` -> scope, `status` -> answer,
`judgments` -> judge, `explanation_fa` -> explanation). An answer of "$echo"
restates the context chunk that best matches the question - grounded by
construction, while the product's own verification layers stay in charge.
A script is test data (synthetic only); it never bypasses the payload recorder.
"""

from __future__ import annotations

import hashlib
import json
import re
from pathlib import Path
from typing import Any

from hr_assistant.core.i18n.fa import MESSAGES_FA
from hr_assistant.core.persian_text import normalize_fa
from hr_assistant.platform.llm.recorder import record as _record
from hr_assistant.platform.llm.types import ChatMessage

FAKE_EMBED_DIM = 8
ECHO = "$echo"
# schema property -> call kind (most specific first)
_KIND_BY_PROPERTY: tuple[tuple[str, str], ...] = (
    ("judgments", "judge"),
    ("in_scope", "scope"),
    ("status", "answer"),
    ("explanation_fa", "explanation"),
)
_MIN_TOKEN_LEN = 3
_QUESTION_RE = re.compile(r"<question>\n(.*?)\n</question>", re.S)
_CONTEXT_RE = re.compile(r"<context>\n(.*?)\n</context>", re.S)
# one context block as built by qa.service.build_context_block:
# "[chunk_id] (doc: ..., ماده N, version: V)\n<clause text>"
_CHUNK_RE = re.compile(r"\[([^\]]+)\] \(doc: [^\n]*\)\n(.*?)(?=\n\n\[|\Z)", re.S)


def call_kind(schema: dict | None) -> str | None:
    """Which product call a schema belongs to (None = not a known kind)."""
    if not isinstance(schema, dict):
        return None
    properties = schema.get("properties", {})
    for prop, kind in _KIND_BY_PROPERTY:
        if prop in properties:
            return kind
    return None


def load_script(path: str) -> dict[str, Any]:
    """Load and validate a script file; fail fast on a bad path (startup error)."""
    file = Path(path)
    if not file.is_file():
        raise ValueError(f"LLM_FAKE_SCRIPT points to a missing file: {path}")
    try:
        script = json.loads(file.read_text(encoding="utf-8"))
    except json.JSONDecodeError as exc:
        raise ValueError(f"LLM_FAKE_SCRIPT is not valid JSON: {path} ({exc})") from exc
    if not isinstance(script, dict):
        raise ValueError(f"LLM_FAKE_SCRIPT must contain a JSON object: {path}")
    return script


def _significant_tokens(text: str) -> set[str]:
    return {t for t in normalize_fa(text).split() if len(t) >= _MIN_TOKEN_LEN}


def echo_answer(question: str, context_block: str) -> dict[str, Any]:
    """Restate the context chunk sharing the most significant tokens with the
    question (first one on ties); unknown when the context has no chunk."""
    chunks = _CHUNK_RE.findall(context_block)
    if not chunks:
        return {"status": "unknown", "text_fa": MESSAGES_FA["unknown_answer"], "claims": []}
    question_tokens = _significant_tokens(question)

    def overlap(chunk: tuple[str, str]) -> int:
        return len(_significant_tokens(chunk[1]) & question_tokens)

    chunk_id, text = max(chunks, key=overlap)
    text = text.strip()
    return {
        "status": "answered",
        "text_fa": text,
        "claims": [{"text_fa": text, "chunk_ids": [chunk_id]}],
    }


class FakeProvider:
    def __init__(self, script_path: str | None = None) -> None:
        self.recorded: list[dict[str, Any]] = []
        self.script: dict[str, Any] | None = None
        self._questions: dict[str, dict[str, Any]] = {}
        self._defaults: dict[str, Any] = {}
        if script_path:
            self.script = load_script(script_path)
            questions = self.script.get("questions", {})
            if not isinstance(questions, dict):
                raise ValueError("LLM_FAKE_SCRIPT: 'questions' must be a JSON object")
            self._questions = {normalize_fa(key): entry for key, entry in questions.items()}
            defaults = self.script.get("default", {})
            if not isinstance(defaults, dict):
                raise ValueError("LLM_FAKE_SCRIPT: 'default' must be a JSON object")
            self._defaults = defaults

    def chat(self, messages: list[ChatMessage], schema: dict | None = None) -> str:
        payload = {"kind": "chat", "messages": messages, "schema": schema}
        self.recorded.append(payload)
        _record(payload)
        if schema is None:
            return "mock-response"
        if self.script is None:
            # Minimal structured response; real schema validation happens in
            # the RAG verifier (M3), not here.
            return json.dumps({"status": "mock"})
        kind = call_kind(schema)
        if kind is None:
            return json.dumps({"status": "mock"})
        return json.dumps(self._scripted(kind, messages[-1]["content"]), ensure_ascii=False)

    def _scripted(self, kind: str, user_content: str) -> Any:
        question_match = _QUESTION_RE.search(user_content)
        question = question_match.group(1) if question_match else ""
        entry = self._questions.get(normalize_fa(question)) if question else None
        response = (entry or {}).get(kind, self._defaults.get(kind, {}))
        if response == ECHO:
            if kind != "answer":
                raise ValueError(f'LLM_FAKE_SCRIPT: "{ECHO}" is only valid for answers')
            context_match = _CONTEXT_RE.search(user_content)
            return echo_answer(question, context_match.group(1) if context_match else "")
        return response

    def embed(self, texts: list[str]) -> list[list[float]]:
        payload = {"kind": "embed", "texts": texts}
        self.recorded.append(payload)
        _record(payload)
        vectors: list[list[float]] = []
        for text in texts:
            digest = hashlib.sha256(text.encode("utf-8")).digest()
            vectors.append([b / 255.0 for b in digest[:FAKE_EMBED_DIM]])
        return vectors
