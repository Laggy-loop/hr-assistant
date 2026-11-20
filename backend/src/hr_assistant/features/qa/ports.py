"""Ports (PLATFORM-STANDARDS §1): Protocols for what the QA feature needs.

Implementations live in adapters/; new sources plug in here (§2.2).
"""

from __future__ import annotations

from dataclasses import dataclass
from typing import Protocol


@dataclass(frozen=True)
class PersonalBalance:
    pid: str
    leave_days_remaining: int
    labeled_synthetic: bool = True  # every personal response carries this label


class PersonalDataSource(Protocol):
    """Source of per-person data for personal answers (FR-05; real system TBD, Q5)."""

    def get_balance(self, pid: str) -> PersonalBalance | None:
        """None = no record for this person (informal staff / unknown pid)."""
