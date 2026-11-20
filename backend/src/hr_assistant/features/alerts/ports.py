"""Ports for the alerts (F2) feature — extension points (PLATFORM-STANDARDS §2.2).

Implementations: SyntheticSource (M4), ClickUpSource read-only stub (M4);
minutes parsing feeds participation events through the same port.
"""

from __future__ import annotations

from datetime import datetime
from typing import Protocol

from hr_assistant.features.alerts.domain.entities import SignalEvent


class SignalSource(Protocol):
    """A source of per-person signal events (FR-06). Implementations: synthetic
    data, ClickUp read-only stub, minutes parser, check-in ingestion."""

    def fetch_events(self, since: datetime | None = None) -> list[SignalEvent]:
        """Return signal events observed since the given time (None = all)."""
