"""Tolerant parsing of structured LLM replies (no imports from the adapter,
so providers and the adapter can both use it without cycles)."""

from __future__ import annotations

import json
import re


def parse_structured(raw: str) -> dict:
    """Parse a structured LLM reply tolerantly: strips markdown fences and
    extracts the first JSON object (some OpenAI-compatible backends wrap the
    JSON in ``` fences or prepend prose)."""
    text = (raw or "").strip()
    if text.startswith("```"):
        text = re.sub(r"^```[a-zA-Z]*\s*", "", text)
        text = re.sub(r"\s*```$", "", text).strip()
    try:
        return json.loads(text)
    except json.JSONDecodeError:
        start, end = text.find("{"), text.rfind("}")
        if start != -1 and end > start:
            return json.loads(text[start : end + 1])
        raise
