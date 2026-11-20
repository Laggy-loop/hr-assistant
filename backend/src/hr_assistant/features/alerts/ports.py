"""Ports for the alerts (F2) feature — extension points (PLATFORM-STANDARDS §2.2).

Implementations arrive with M4 (SyntheticSource, ClickUpSource stub).
"""

from __future__ import annotations

from dataclasses import dataclass
from datetime import datetime
from typing import Literal, Protocol


@dataclass(frozen=True)
class SignalEvent:
    pid: str
    signal: Literal["task_slip", "meeting_participation", "checkin_observation", "leave"]
    source: str
    occurred_at: datetime
    value: dict


class SignalSource(Protocol):
    """A source of per-person signal events (FR-06). Implementations: synthetic
    data, ClickUp read-only stub, minutes parser, check-in ingestion."""

    def fetch_events(self, since: datetime | None = None) -> list[SignalEvent]:
        """Return signal events observed since the given time (None = all)."""
