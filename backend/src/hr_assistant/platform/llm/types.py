"""Shared type definitions for the LLM adapter layer (kept separate to avoid
circular imports between the adapter and its providers)."""

from __future__ import annotations

from typing import Literal, TypedDict


class ChatMessage(TypedDict):
    role: Literal["system", "user", "assistant"]
    content: str


# "fake" is the deterministic test/demo provider (PLATFORM-STANDARDS §5.2);
# "mock" kept as a deprecated alias.
ProviderName = Literal["anthropic", "openai_compat", "fake", "mock"]
