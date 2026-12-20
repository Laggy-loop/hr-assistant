"""LLM settings (SRS v0.2.2 §2.1): env-only config with the empty-env trap fixed.

Rules:
- FR-LLM-01: every key listed in .env.example with defaults; LLM_PROVIDER
  defaults to `fake` in .env.example.
- FR-LLM-02: empty strings are treated as UNSET for every LLM key (the 0.2.1
  empty-env trap). An empty/unknown LLM_PROVIDER outside the `test` env raises
  a startup error that NAMES the variable (AT-LLM-02).
"""

from __future__ import annotations

from typing import Literal

from pydantic import model_validator
from pydantic_settings import BaseSettings, SettingsConfigDict

KNOWN_PROVIDERS = ("anthropic", "openai_compat", "fake", "mock")
# Environments where an empty LLM_PROVIDER resolves to `fake` instead of a
# startup error: pytest runs (ENVIRONMENT unset -> "development") and CI ("test").
TEST_ENVS = ("test", "development")


class LLMSettings(BaseSettings):
    model_config = SettingsConfigDict(env_file=".env", env_file_encoding="utf-8", extra="ignore")

    llm_provider: str = ""  # empty -> fake in test env, startup error otherwise
    anthropic_model: str = ""
    anthropic_api_key: str = ""
    openai_compat_base_url: str = ""
    openai_compat_model: str = ""
    openai_compat_api_key: str = ""

    llm_timeout_s: int = 60
    llm_max_retries: int = 2
    llm_retry_backoff_s: float = 1.0  # exponential base; tests set 0
    llm_temperature: float = 0.0
    llm_max_tokens: int = 1024
    llm_structured_mode: Literal["auto", "json_schema", "json_object", "prompt"] = "auto"
    # Optional JSON script for the `fake` provider (M7): canned replies keyed by
    # question so the offline e2e/demo stack can exercise the answered path too.
    # Empty = the bare mock replies. Has no effect on any other provider.
    llm_fake_script: str = ""

    @model_validator(mode="after")
    def _resolve_provider(self) -> LLMSettings:
        from hr_assistant.core.settings import get_settings

        provider = (self.llm_provider or "").strip().lower()
        if not provider:
            env = get_settings().environment
            if env in TEST_ENVS:
                provider = "fake"
            else:
                # AT-LLM-02: the error NAMES the variable
                raise ValueError(
                    "LLM_PROVIDER is empty - set it in .env "
                    "(LLM_PROVIDER=fake | anthropic | openai_compat)"
                )
        if provider not in KNOWN_PROVIDERS:
            raise ValueError(
                f"LLM_PROVIDER={provider!r} is unknown - expected one of {KNOWN_PROVIDERS}"
            )
        self.llm_provider = provider  # type: ignore[assignment]
        return self

    @property
    def is_configured(self) -> bool:
        """True when the active provider has the keys it needs (FR-LIVE-01)."""
        if self.llm_provider == "anthropic":
            return bool(self.anthropic_model)
        if self.llm_provider == "openai_compat":
            return bool(self.openai_compat_base_url and self.openai_compat_model)
        return True  # fake/mock always usable
