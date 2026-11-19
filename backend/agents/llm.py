"""LLM adapter (BUILD-SPEC FR-16).

Every LLM call in the product goes through `LLMAdapter`. The adapter:

1. Exposes `chat(messages, schema=None)` and `embed(texts)` — callers never
   touch provider SDKs directly (AGENTS.md hard rule 6).
2. Enforces pseudonymization: an `IdentityRegistry` holds every known
   `pid -> display_name` pair; any outbound payload containing a registered
   display name raises `PrivacyViolationError` BEFORE the provider is
   contacted (AT-LLM-01). Passing `pid`s only is therefore enforced, not
   merely encouraged.
3. Selects the provider from env (`LLM_PROVIDER`): `anthropic` (default),
   `openai_compat`, or `mock` for tests. Model ids come from env, never
   hard-coded (PRD §7.2 "قابل تعویض بودن لایه مدل").

Structured output (`schema=...`) is a JSON-Schema dict; providers translate
it to their native mechanism, falling back to prompt-level instructions.
"""

from __future__ import annotations

import json
import os
from typing import TypedDict

from pydantic_settings import BaseSettings, SettingsConfigDict

from backend.agents.providers.mock import MockProvider
from backend.agents.types import ChatMessage, ProviderName

__all__ = [
    "ChatMessage",
    "IdentityRegistry",
    "LLMAdapter",
    "LLMSettings",
    "PrivacyViolationError",
    "ProviderName",
]


class PrivacyViolationError(RuntimeError):
    """Raised when an outbound LLM payload contains a registered display name."""


class IdentityRegistry:
    """Known pid -> display_name pairs, used to block names from reaching LLMs."""

    def __init__(self) -> None:
        self._names: dict[str, str] = {}  # display_name -> pid

    def register(self, pid: str, display_name: str) -> None:
        if display_name:
            self._names[display_name] = pid

    def violations_in(self, text: str) -> list[str]:
        """Return display names found in `text` (whole-name, case-sensitive match)."""
        return [name for name in self._names if name and name in text]

    def scan_messages(self, messages: list[ChatMessage]) -> None:
        for message in messages:
            found = self.violations_in(message["content"])
            if found:
                raise PrivacyViolationError(
                    f"outbound LLM payload contains registered display name(s): {found}; "
                    "pseudonymize people (send pids only) before calling the LLM adapter"
                )


class LLMSettings(BaseSettings):
    model_config = SettingsConfigDict(env_file=".env", env_file_encoding="utf-8", extra="ignore")

    llm_provider: ProviderName = "anthropic"
    anthropic_model: str = ""        # model id from env; never hard-coded
    anthropic_api_key: str = ""
    openai_compat_base_url: str = ""
    openai_compat_model: str = ""
    openai_compat_api_key: str = ""


def parse_structured(raw: str) -> dict:
    """Parse a structured LLM reply tolerantly: strips markdown fences and
    extracts the first JSON object (some OpenAI-compatible backends wrap the
    JSON in ``` fences or prepend prose)."""
    import re as _re

    text = (raw or "").strip()
    if text.startswith("```"):
        text = _re.sub(r"^```[a-zA-Z]*\s*", "", text)
        text = _re.sub(r"\s*```$", "", text).strip()
    try:
        return json.loads(text)
    except json.JSONDecodeError:
        start, end = text.find("{"), text.rfind("}")
        if start != -1 and end > start:
            return json.loads(text[start : end + 1])
        raise


class LLMAdapter:
    """Single entry point for chat and embedding calls."""

    def __init__(self, provider: ProviderName | None = None,
                 registry: IdentityRegistry | None = None,
                 provider_instance=None):
        """`provider_instance` injects a duck-typed provider directly (test hook)."""
        self.registry = registry or IdentityRegistry()
        if provider_instance is not None:
            self.provider_name: ProviderName = "custom"
            self._provider = provider_instance
            return
        settings = LLMSettings()
        self.provider_name: ProviderName = provider or settings.llm_provider
        self._provider = self._build_provider(self.provider_name, settings)

    def _build_provider(self, name: ProviderName, settings: LLMSettings):
        if name == "mock":
            return MockProvider()
        if name == "anthropic":
            if not settings.anthropic_model:
                raise ValueError("ANTHROPIC_MODEL must be set for provider 'anthropic' (model ids come from env)")
            from backend.agents.providers.anthropic_provider import AnthropicProvider

            return AnthropicProvider(model=settings.anthropic_model, api_key=settings.anthropic_api_key)
        if name == "openai_compat":
            if not (settings.openai_compat_base_url and settings.openai_compat_model):
                raise ValueError(
                    "OPENAI_COMPAT_BASE_URL and OPENAI_COMPAT_MODEL must be set for provider 'openai_compat'"
                )
            from backend.agents.providers.openai_compat import OpenAICompatProvider

            return OpenAICompatProvider(
                base_url=settings.openai_compat_base_url,
                model=settings.openai_compat_model,
                api_key=settings.openai_compat_api_key,
            )
        raise ValueError(f"unknown LLM provider: {name!r}")

    def chat(self, messages: list[ChatMessage], schema: dict | None = None) -> str:
        """Send a chat completion. Raises PrivacyViolationError if any message
        contains a registered display name."""
        self.registry.scan_messages(messages)
        return self._provider.chat(messages, schema)

    def embed(self, texts: list[str]) -> list[list[float]]:
        """Embed texts. Same privacy scan applies — embeds are LLM-provider calls too."""
        self.registry.scan_messages([{"role": "user", "content": t} for t in texts])
        return self._provider.embed(texts)


def get_adapter(provider: ProviderName | None = None) -> LLMAdapter:
    """Convenience factory; honours LLM_PROVIDER via env when provider is None."""
    return LLMAdapter(provider=provider)
