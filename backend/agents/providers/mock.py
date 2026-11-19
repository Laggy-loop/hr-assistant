"""Deterministic mock provider.

Records every outbound payload so tests can assert what would have been sent
to a real LLM (AT-LLM-01). Embeddings are derived from a hash of the input so
they are stable and reproducible without network access.
"""

from __future__ import annotations

import hashlib
import json
from typing import Any

from backend.agents.types import ChatMessage

MOCK_EMBED_DIM = 8


class MockProvider:
    def __init__(self) -> None:
        self.recorded: list[dict[str, Any]] = []

    def chat(self, messages: list[ChatMessage], schema: dict | None = None) -> str:
        self.recorded.append({"kind": "chat", "messages": messages, "schema": schema})
        if schema is not None:
            # Minimal structured response; real schema validation happens in
            # the RAG verifier (M3), not here.
            return json.dumps({"status": "mock"})
        return "mock-response"

    def embed(self, texts: list[str]) -> list[list[float]]:
        self.recorded.append({"kind": "embed", "texts": texts})
        vectors: list[list[float]] = []
        for text in texts:
            digest = hashlib.sha256(text.encode("utf-8")).digest()
            vectors.append([b / 255.0 for b in digest[:MOCK_EMBED_DIM]])
        return vectors
