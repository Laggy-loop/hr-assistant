"""OpenAI-compatible chat provider (e.g. relays like HY24, vLLM/Ollama backends).

Thin httpx client against an OpenAI-compatible /chat/completions endpoint;
base URL and model id come from env. Structured output tries native
`response_format: json_schema` first; if the backend rejects it or returns an
unparseable body, it retries once with the schema as a prompt-level
instruction (many relays ignore response_format).
"""

from __future__ import annotations

import json

import httpx

from hr_assistant.platform.llm.adapter import parse_structured
from hr_assistant.platform.llm.types import ChatMessage


class OpenAICompatProvider:
    def __init__(self, base_url: str, model: str, api_key: str) -> None:
        self.base_url = base_url.rstrip("/")
        self.model = model
        self.api_key = api_key

    def _schema_instruction(self, schema: dict) -> str:
        return (
            "Respond ONLY with a single JSON object (no prose, no markdown "
            f"fences) matching this JSON schema:\n{json.dumps(schema)}"
        )

    def _post(self, body: dict) -> httpx.Response:
        headers = {"content-type": "application/json"}
        if self.api_key:
            headers["authorization"] = f"Bearer {self.api_key}"
        return httpx.post(
            f"{self.base_url}/chat/completions", headers=headers, json=body, timeout=120
        )

    def chat(self, messages: list[ChatMessage], schema: dict | None = None) -> str:
        payload_messages: list[dict] = [
            {"role": m["role"], "content": m["content"]} for m in messages
        ]
        if schema is not None:
            payload_messages.append({"role": "system", "content": self._schema_instruction(schema)})

        last_err: Exception | None = None
        for use_response_format in (True, False):  # native first, prompt-only fallback
            body: dict = {"model": self.model, "messages": payload_messages}
            if schema is not None and use_response_format:
                body["response_format"] = {
                    "type": "json_schema",
                    "json_schema": {"name": "structured_output", "schema": schema},
                }
            try:
                resp = self._post(body)
                if resp.status_code >= 400 and use_response_format:
                    last_err = RuntimeError(
                        f"openai_compat HTTP {resp.status_code}: {resp.text[:200]}"
                    )
                    continue  # fall back without response_format
                resp.raise_for_status()
                data = resp.json()
                content = data["choices"][0]["message"].get("content") or ""
                if not content.strip():
                    raise ValueError("empty content in chat completion")
                return json.dumps(parse_structured(content), ensure_ascii=False)
            except (ValueError, KeyError, IndexError, json.JSONDecodeError) as exc:
                last_err = exc
                if use_response_format:
                    continue
                raise RuntimeError(f"openai_compat unparseable response: {exc}") from exc
        raise RuntimeError(f"openai_compat chat failed: {last_err}")

    def embed(self, texts: list[str]) -> list[list[float]]:
        headers = {"content-type": "application/json"}
        if self.api_key:
            headers["authorization"] = f"Bearer {self.api_key}"
        resp = httpx.post(
            f"{self.base_url}/embeddings",
            headers=headers,
            json={"model": self.model, "input": texts},
            timeout=120,
        )
        resp.raise_for_status()
        data = resp.json()
        return [item["embedding"] for item in data["data"]]
