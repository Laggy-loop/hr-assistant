"""Global payload recorder for the fake LLM provider (AT-LLM-01 visualized in
the Test Console §6.2)."""

from __future__ import annotations

from typing import Any

_RECORDS: list[dict[str, Any]] = []


def record(payload: dict[str, Any]) -> None:
    _RECORDS.append(payload)


def get_recorded_payloads() -> list[dict[str, Any]]:
    return list(_RECORDS)


def clear() -> None:
    _RECORDS.clear()
