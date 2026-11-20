"""Anthropic Messages API provider (default per FR-16).

Thin httpx client; the API key and model id come from env via LLMSettings.
Structured output: when `schema` is given, the request uses a tool whose
input_schema is the provided JSON Schema and the assistant is asked to fill it.
"""

from __future__ import annotations

import json

import httpx

from hr_assistant.platform.llm.types import ChatMessage

API_URL = "https://api.anthropic.com/v1/messages"
API_VERSION = "2023-06-01"


class AnthropicProvider:
    def __init__(self, model: str, api_key: str) -> None:
        self.model = model
        self.api_key = api_key

    def chat(self, messages: list[ChatMessage], schema: dict | None = None) -> str:
        system_parts = [m["content"] for m in messages if m["role"] == "system"]
        turns = [m for m in messages if m["role"] != "system"]
        body: dict = {
            "model": self.model,
            "max_tokens": 2048,
            "messages": [{"role": m["role"], "content": m["content"]} for m in turns],
        }
        tools = None
        if schema is not None:
            tools = [
                {
                    "name": "structured_output",
                    "description": "Return the answer exactly in this JSON schema.",
                    "input_schema": schema,
                }
            ]
            body["tools"] = tools
            body["tool_choice"] = {"type": "tool", "name": "structured_output"}
        if system_parts:
            body["system"] = "\n".join(system_parts)

        resp = httpx.post(
            API_URL,
            headers={
                "x-api-key": self.api_key,
                "anthropic-version": API_VERSION,
                "content-type": "application/json",
            },
            json=body,
            timeout=120,
        )
        resp.raise_for_status()
        data = resp.json()
        if schema is not None:
            for block in data.get("content", []):
                if block.get("type") == "tool_use":
                    return json.dumps(block.get("input", {}))
        parts = [b.get("text", "") for b in data.get("content", []) if b.get("type") == "text"]
        return "".join(parts)

    def embed(self, texts: list[str]) -> list[list[float]]:
        raise NotImplementedError(
            "Anthropic does not expose an embedding endpoint; use the embedding "
            "provider configured for retrieval (BGE-M3, wired in M2)."
        )
