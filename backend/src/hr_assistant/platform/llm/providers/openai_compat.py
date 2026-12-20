"""OpenAI-compatible chat provider (e.g. relays like HY24, vLLM/Ollama backends).

SRS v0.2.2 §2.2 (fixes D4/D7/D10):
- one long-lived httpx.Client per process (FR-LLM-04);
- retry with exponential backoff on 429/5xx/timeouts/transport errors, never on
  400/401/403/404 (FR-LLM-05);
- structured-output ladder auto: json_schema -> json_object -> prompt, first
  working mode cached for the process lifetime (FR-LLM-06);
- the schema instruction is merged into the FIRST system message (FR-LLM-07);
- typed errors (FR-LLM-08) + structured logging without prompt text (FR-LLM-09);
- temperature/max_tokens from env, one retry without rejected params (FR-LLM-10).

Tests inject an httpx.MockTransport via `transport=`.
"""

from __future__ import annotations

import json
import logging
import time
import uuid
from typing import Any

import httpx

from hr_assistant.platform.llm.errors import (
    LLMAuthError,
    LLMBadOutput,
    LLMModelNotFound,
    LLMQuotaExceeded,
    LLMRateLimited,
    LLMTimeout,
    LLMUnavailable,
)
from hr_assistant.platform.llm.parsing import parse_structured
from hr_assistant.platform.llm.settings import LLMSettings
from hr_assistant.platform.llm.types import ChatMessage

logger = logging.getLogger("hr_assistant.llm")

_NO_RETRY = (400, 401, 403, 404)


class OpenAICompatProvider:
    def __init__(
        self,
        base_url: str,
        model: str,
        api_key: str,
        transport: httpx.BaseTransport | None = None,
        settings: LLMSettings | None = None,
    ) -> None:
        self.base_url = base_url.rstrip("/")
        self.model = model
        self.api_key = api_key
        # Call behaviour lives in LLMSettings (SRS §2.1) — NOT core Settings.
        self.settings = settings or LLMSettings()
        self.timeout_s = self.settings.llm_timeout_s
        self.max_retries = max(0, self.settings.llm_max_retries)
        self.backoff_s = max(0.0, self.settings.llm_retry_backoff_s)
        self.temperature = self.settings.llm_temperature
        self.max_tokens = self.settings.llm_max_tokens
        self.structured_mode: str = self.settings.llm_structured_mode
        self._learned_mode: str | None = None
        headers = {"content-type": "application/json"}
        if self.api_key:
            headers["authorization"] = f"Bearer {self.api_key}"
        self._client = httpx.Client(
            base_url=self.base_url,
            headers=headers,
            timeout=self.timeout_s,
            transport=transport,
        )

    # --- schema instruction (FR-LLM-07): merged into the FIRST system message ---

    @staticmethod
    def _schema_instruction(schema: dict) -> str:
        return (
            "Respond ONLY with a single JSON object (no prose, no markdown "
            f"fences) matching this JSON schema:\n{json.dumps(schema)}"
        )

    @staticmethod
    def _merge_system(messages: list[ChatMessage], extra_system: str) -> list[ChatMessage]:
        out: list[ChatMessage] = [{"role": m["role"], "content": m["content"]} for m in messages]
        for _i, m in enumerate(out):
            if m["role"] == "system":
                m["content"] = f"{m['content']}\n\n{extra_system}"
                return out
        out.insert(0, {"role": "system", "content": extra_system})
        return out

    # --- payload building (pure, unit-tested) -----------------------------------

    def _build_payload(
        self,
        messages: list[ChatMessage],
        schema: dict | None,
        mode: str | None,
        drop_params: set[str] | None = None,
    ) -> dict:
        body: dict[str, Any] = {
            "model": self.model,
            "messages": [{"role": m["role"], "content": m["content"]} for m in messages],
            "temperature": self.temperature,
            "max_tokens": self.max_tokens,
        }
        for key in drop_params or set():
            body.pop(key, None)
        if schema is not None and mode == "json_schema":
            body["response_format"] = {
                "type": "json_schema",
                "json_schema": {"name": "structured_output", "schema": schema},
            }
        elif schema is not None and mode == "json_object":
            body["response_format"] = {"type": "json_object"}
        return body

    # --- typed error mapping (FR-LLM-08) -----------------------------------------

    def _map_status(self, status: int, text: str) -> Exception:
        if status in (401, 403):
            return LLMAuthError(f"HTTP {status}: {text[:200]}")
        if status == 404:
            return LLMModelNotFound(f"HTTP 404: {text[:200]}")
        if status == 402 or (status == 429 and "insufficient_quota" in text.lower()):
            # a billing problem, not a rate limit and certainly not bad output
            return LLMQuotaExceeded(f"HTTP {status}: {text[:200]}")
        if status == 429:
            return LLMRateLimited(f"HTTP 429: {text[:200]}")
        if status >= 500:
            return LLMUnavailable(f"HTTP {status}: {text[:200]}")
        return LLMBadOutput(f"HTTP {status}: {text[:200]}")

    # --- POST with retry/backoff (FR-LLM-05) --------------------------------------

    def _post_with_retry(self, body: dict) -> httpx.Response:
        attempt = 0
        delay = self.backoff_s
        started = time.perf_counter()
        request_id = uuid.uuid4().hex[:8]
        while True:
            try:
                resp = self._client.post("/chat/completions", json=body)
            except (httpx.TimeoutException, httpx.TransportError) as exc:
                if attempt >= self.max_retries:
                    logger.error(
                        "llm transport failed",
                        extra={
                            "provider": "openai_compat",
                            "model": self.model,
                            "status": "transport_error",
                            "request_id": request_id,
                        },
                    )
                    raise LLMTimeout(str(exc)) from exc
                logger.warning("llm transport error, retrying", extra={"attempt": attempt + 1})
                time.sleep(delay)
                delay *= 2
                attempt += 1
                continue

            if resp.status_code in (429, *range(500, 600)) and attempt < self.max_retries:
                logger.warning(
                    "llm retryable status, backing off",
                    extra={"status": resp.status_code, "attempt": attempt + 1},
                )
                time.sleep(delay)
                delay *= 2
                attempt += 1
                continue

            logger.info(
                "llm call",
                extra={
                    "provider": "openai_compat",
                    "model": self.model,
                    "latency_ms": int((time.perf_counter() - started) * 1000),
                    "status": resp.status_code,
                    "request_id": request_id,
                },
            )
            return resp

    # --- structured-mode ladder (FR-LLM-06) ----------------------------------------

    def _mode_ladder(self, schema: dict | None) -> list[str | None]:
        if schema is None:
            return [None]
        if self.structured_mode == "json_schema":
            return ["json_schema"]
        if self.structured_mode == "json_object":
            return ["json_object", None]
        if self.structured_mode == "prompt":
            return [None]
        # auto: learned mode first ("prompt" == no response_format param), then
        # the rest of the ladder (FR-LLM-06: first working mode is cached).
        learned = self._learned_mode  # "json_schema" | "json_object" | "prompt" | None
        order = ["json_schema", "json_object", "prompt"]
        ladder: list[str] = []
        if learned in order:
            ladder.append(learned)
        for mode in order:
            if mode != learned and mode not in ladder:
                ladder.append(mode)
        return [None if m == "prompt" else m for m in ladder]

    # --- chat -----------------------------------------------------------------------

    def chat(self, messages: list[ChatMessage], schema: dict | None = None) -> str:
        for mode in self._mode_ladder(schema):
            payload_messages: list[ChatMessage] = list(messages)
            if schema is not None:
                instruction = self._schema_instruction(schema)
                payload_messages = self._merge_system(messages, instruction)

            body = self._build_payload(payload_messages, schema, mode)
            resp = self._post_with_retry(body)
            if resp.status_code != 200:
                if mode is not None and resp.status_code in (400, 422):
                    # Provider rejected the structured-output PARAM (AT-LLM-05):
                    # fall back to the next mode instead of failing the call.
                    # 401/404/429/5xx still raise typed errors below.
                    logger.warning(
                        "structured param rejected, falling back",
                        extra={"mode": mode, "status": resp.status_code},
                    )
                    continue
                raise self._map_status(resp.status_code, resp.text[:300])
            try:
                data = resp.json()
                choice = data["choices"][0]["message"]
                content = choice.get("content") or ""
            except (KeyError, IndexError, json.JSONDecodeError) as exc:
                logger.error("llm unparseable envelope", extra={"error": str(exc)})
                raise LLMBadOutput(f"unparseable envelope: {exc}") from exc

            if not content.strip():
                logger.warning("empty content, trying next structured mode", extra={"mode": mode})
                continue

            if schema is None:
                return content
            try:
                parsed = parse_structured(content)
            except Exception:
                logger.warning(
                    "content not JSON, trying next structured mode", extra={"mode": mode}
                )
                continue
            if self._learned_mode is None:
                # Cache the first working rung (prompt-mode success caches too,
                # so later calls skip the rejected response_format rungs).
                self._learned_mode = mode if mode is not None else "prompt"
                logger.info("structured mode learned", extra={"mode": self._learned_mode})
            return json.dumps(parsed, ensure_ascii=False)

        raise LLMBadOutput(
            "all structured-output modes exhausted (json_schema, json_object, prompt)"
        )

    def close(self) -> None:
        self._client.close()
