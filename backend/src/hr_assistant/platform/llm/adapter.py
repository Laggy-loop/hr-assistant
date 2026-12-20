"""LLM adapter (BUILD-SPEC FR-16, SRS v0.2.2 §2.2).

Every LLM call in the product goes through `LLMAdapter`. The adapter:

1. Exposes `chat(messages, schema=None)` and `embed(texts)` — callers never
   touch provider SDKs directly (AGENTS.md hard rule 6).
2. Enforces pseudonymization: an `IdentityRegistry` holds every known
   `pid -> display_name` pair; any outbound payload containing a registered
   display name raises `PrivacyViolationError` BEFORE the provider is
   contacted (AT-LLM-01). Passing `pid`s only is therefore enforced, not
   merely encouraged.
3. Selects the provider from env (`LLM_PROVIDER`) via the validated
   `LLMSettings` (platform/llm/settings.py): `anthropic`, `openai_compat`, or
   `fake` (deterministic, records payloads — default for test/demo per
   PLATFORM-STANDARDS §5.2). Model ids come from env, never hard-coded
   (PRD §7.2 "قابل تعویض بودن لایه مدل").
4. `get_llm_adapter()` is a process-wide singleton: one adapter = one
   long-lived provider client per process (FR-LLM-12). `reset_llm_adapter()`
   clears it for tests that change env.

Structured output (`schema=...`) is a JSON-Schema dict; providers translate
it to their native mechanism, falling back to prompt-level instructions.
"""

from __future__ import annotations

import time
from typing import Any

from sqlalchemy.engine import Engine

from hr_assistant.platform.llm.parsing import parse_structured
from hr_assistant.platform.llm.providers.fake import FakeProvider
from hr_assistant.platform.llm.settings import LLMSettings
from hr_assistant.platform.llm.types import ChatMessage, ProviderName

__all__ = [
    "ChatMessage",
    "IdentityRegistry",
    "LLMAdapter",
    "LLMSettings",
    "PrivacyViolationError",
    "ProviderName",
    "parse_structured",
    "probe_llm",
    "list_models",
    "register_identities",
    "current_llm_adapter",
    "get_llm_adapter",
    "reset_llm_adapter",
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


def register_identities(registry: IdentityRegistry, engine: Engine) -> int:
    """Fill `registry` with every known `pid -> display_name` pair.

    The running app calls this at startup and after /dev/seed, so the privacy
    scan guards real traffic (AT-LLM-01) — not only tests that build a registry
    by hand. Names added later need the same call (restart or re-seed).
    Returns the number of names registered."""
    from sqlalchemy import text

    registered = 0
    with engine.connect() as conn:
        for pid, display_name in conn.execute(
            text("SELECT pid, display_name FROM person_identity")
        ):
            registry.register(pid, display_name)
            registered += 1
    return registered


class LLMAdapter:
    """Single entry point for chat and embedding calls."""

    def __init__(
        self,
        provider: ProviderName | None = None,
        registry: IdentityRegistry | None = None,
        provider_instance: Any | None = None,
    ) -> None:
        """`provider_instance` injects a duck-typed provider directly (test hook)."""
        self.registry = registry or IdentityRegistry()
        # provider_name is a plain str: injected instances report "custom".
        if provider_instance is not None:
            self.provider_name: str = "custom"
            self.settings = LLMSettings()
            self._provider: Any = provider_instance
            return
        settings = LLMSettings()
        self.settings = settings
        self.provider_name = str(provider or settings.llm_provider)
        self._provider = self._build_provider(self.provider_name, settings)

    def _build_provider(self, name: str, settings: LLMSettings) -> Any:
        if name in ("fake", "mock"):  # "mock" kept as deprecated alias
            return FakeProvider(script_path=settings.llm_fake_script or None)
        if name == "anthropic":
            if not settings.anthropic_model:
                raise ValueError(
                    "ANTHROPIC_MODEL must be set for provider 'anthropic' (model ids come from env)"
                )
            from hr_assistant.platform.llm.providers.anthropic_provider import AnthropicProvider

            return AnthropicProvider(
                model=settings.anthropic_model, api_key=settings.anthropic_api_key
            )
        if name == "openai_compat":
            if not (settings.openai_compat_base_url and settings.openai_compat_model):
                raise ValueError(
                    "OPENAI_COMPAT_BASE_URL and OPENAI_COMPAT_MODEL must be set for provider 'openai_compat'"
                )
            from hr_assistant.platform.llm.providers.openai_compat import OpenAICompatProvider

            return OpenAICompatProvider(
                base_url=settings.openai_compat_base_url,
                model=settings.openai_compat_model,
                api_key=settings.openai_compat_api_key,
                settings=settings,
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

    def close(self) -> None:
        """Release the provider's transport, if it holds one."""
        closer = getattr(self._provider, "close", None)
        if callable(closer):
            closer()


def get_adapter(provider: ProviderName | None = None) -> LLMAdapter:
    """Convenience factory; honours LLM_PROVIDER via env when provider is None."""
    return LLMAdapter(provider=provider)


_adapter_singleton: LLMAdapter | None = None


def get_llm_adapter() -> LLMAdapter:
    """Process-wide adapter (FR-LLM-12: one adapter = one client per process).

    Builds on first call, reuses afterwards. Raises on an unconfigured
    provider outside the test env (AT-LLM-02) — the app factory calls this
    once at startup, so a bad LLM_PROVIDER fails fast, not per-request.
    """
    global _adapter_singleton
    if _adapter_singleton is None:
        _adapter_singleton = LLMAdapter()
    return _adapter_singleton


def reset_llm_adapter() -> None:
    """Drop the singleton (tests that monkeypatch env must call this first)."""
    global _adapter_singleton
    if _adapter_singleton is not None:
        _adapter_singleton.close()
        _adapter_singleton = None


def current_llm_adapter() -> LLMAdapter | None:
    """The process-wide adapter when one was already built - never builds one
    (dev tooling refreshes its identity registry without triggering AT-LLM-02)."""
    return _adapter_singleton


def probe_llm(adapter: LLMAdapter) -> dict[str, Any]:
    """One tiny chat against the configured model (SRS v0.2.2 FR-LIVE-01).

    Returns {ok, model, latency_ms, checked_at, error}. Never raises.
    """
    from datetime import UTC, datetime

    started = time.perf_counter()
    checked_at = datetime.now(UTC).isoformat()
    model_id = (
        getattr(adapter._provider, "model", None)
        or adapter.settings.openai_compat_model
        or adapter.settings.anthropic_model
        or adapter.provider_name
    )
    try:
        adapter.chat([{"role": "user", "content": "Reply with: ok"}])
        return {
            "ok": True,
            "model": model_id,
            "latency_ms": int((time.perf_counter() - started) * 1000),
            "checked_at": checked_at,
            "error": None,
        }
    except Exception as exc:  # noqa: BLE001 - the probe must never raise
        return {
            "ok": False,
            "model": model_id,
            "latency_ms": int((time.perf_counter() - started) * 1000),
            "checked_at": checked_at,
            "error": str(exc)[:300],
        }


def list_models() -> list[str]:
    """GET {base}/models for the openai_compat provider (SRS FR-LLM-03,
    `make llm-models`). Raises typed errors on auth/config problems."""
    import httpx

    from hr_assistant.platform.llm.errors import LLMUnavailable

    settings = LLMSettings()
    if settings.llm_provider != "openai_compat" or not settings.openai_compat_base_url:
        raise LLMUnavailable("llm-models needs LLM_PROVIDER=openai_compat and a base URL")
    headers = {}
    if settings.openai_compat_api_key:
        headers["authorization"] = f"Bearer {settings.openai_compat_api_key}"
    resp = httpx.get(
        settings.openai_compat_base_url.rstrip("/") + "/models",
        headers=headers,
        timeout=settings.llm_timeout_s,
    )
    resp.raise_for_status()
    return [m["id"] for m in resp.json().get("data", [])]
