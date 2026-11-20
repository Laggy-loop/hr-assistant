"""Domain entities for the alerts feature (pure data, no I/O)."""

from __future__ import annotations

from dataclasses import dataclass, field
from datetime import datetime
from typing import Literal

Signal = Literal["task_slip", "meeting_participation", "checkin_observation", "leave"]


@dataclass(frozen=True)
class SignalEvent:
    """One observed event about one person (pid-pseudonymous)."""

    pid: str
    signal: Signal
    source: str
    occurred_at: datetime
    value: dict = field(default_factory=dict)


@dataclass
class WeeklyFeature:
    """One signal aggregated over one week for one person."""

    pid: str
    signal: Signal
    week_start: datetime
    value: float


@dataclass
class BaselineEstimate:
    """Robust baseline for one person+signal (FR-07)."""

    pid: str
    signal: Signal
    center: float
    scale: float
    confidence: Literal["low", "medium", "high"]
    history_len: int


@dataclass
class Deviation:
    """One window's deviation of a signal vs the person's own baseline (FR-08)."""

    pid: str
    signal: Signal
    week_start: datetime
    value: float
    robust_z: float
    deviated: bool
    cusum_drifting: bool
    baseline_confidence: Literal["low", "medium", "high"]
