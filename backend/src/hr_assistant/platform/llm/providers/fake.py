"""Deterministic fake provider (PLATFORM-STANDARDS §5.2: default in test/demo).

Records every outbound payload so tests can assert what would have been sent
to a real LLM (AT-LLM-01) and the Test Console can visualize it. Embeddings
are derived from a hash of the input so they are stable and reproducible
without network access.
"""

from __future__ import annotations

import hashlib
import json
from typing import Any

from hr_assistant.platform.llm.recorder import record as _record
from hr_assistant.platform.llm.types import ChatMessage

FAKE_EMBED_DIM = 8


class FakeProvider:
    def __init__(self) -> None:
        self.recorded: list[dict[str, Any]] = []

    def chat(self, messages: list[ChatMessage], schema: dict | None = None) -> str:
        payload = {"kind": "chat", "messages": messages, "schema": schema}
        self.recorded.append(payload)
        _record(payload)
        if schema is not None:
            # Minimal structured response; real schema validation happens in
            # the RAG verifier (M3), not here.
            return json.dumps({"status": "mock"})
        return "mock-response"

    def embed(self, texts: list[str]) -> list[list[float]]:
        payload = {"kind": "embed", "texts": texts}
        self.recorded.append(payload)
        _record(payload)
        vectors: list[list[float]] = []
        for text in texts:
            digest = hashlib.sha256(text.encode("utf-8")).digest()
            vectors.append([b / 255.0 for b in digest[:FAKE_EMBED_DIM]])
        return vectors
