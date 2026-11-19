"""OpenAI-compatible chat provider (e.g. vLLM/Ollama backends for the pilot).

Thin httpx client against an OpenAI-compatible /chat/completions endpoint;
base URL and model id come from env. Structured output uses response_format
json_schema when supported, else falls back to a prompt-level instruction.
"""

from __future__ import annotations

import json

import httpx

from backend.agents.llm import ChatMessage


class OpenAICompatProvider:
    def __init__(self, base_url: str, model: str, api_key: str) -> None:
        self.base_url = base_url.rstrip("/")
        self.model = model
        self.api_key = api_key

    def chat(self, messages: list[ChatMessage], schema: dict | None = None) -> str:
        payload_messages: list[dict] = [{"role": m["role"], "content": m["content"]} for m in messages]
        body: dict = {"model": self.model, "messages": payload_messages}
        if schema is not None:
            body["response_format"] = {
                "type": "json_schema",
                "json_schema": {"name": "structured_output", "schema": schema},
            }
        headers = {"content-type": "application/json"}
        if self.api_key:
            headers["authorization"] = f"Bearer {self.api_key}"
        resp = httpx.post(f"{self.base_url}/chat/completions", headers=headers, json=body, timeout=120)
        resp.raise_for_status()
        data = resp.json()
        try:
            content = data["choices"][0]["message"]["content"]
        except (KeyError, IndexError) as exc:
            raise RuntimeError(f"unexpected openai_compat response shape: {data}") from exc
        if schema is not None and isinstance(content, str) and content.strip():
            json.loads(content)  # validate; verifier re-checks in M3
        return content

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
