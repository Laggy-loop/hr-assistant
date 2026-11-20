"""Injectable clock (PLATFORM-STANDARDS §3: never datetime.now() in domain/service code).

Time is obtained only through a Clock implementation, so tests can freeze or
advance time deterministically (Test Console "time travel", /dev/clock/advance).
"""

from __future__ import annotations

from datetime import UTC, datetime
from typing import Protocol


class Clock(Protocol):
    def now(self) -> datetime:
        """Current timezone-aware UTC time."""


class SystemClock:
    """Production clock backed by the wall clock."""

    def now(self) -> datetime:
        return datetime.now(UTC)


class FrozenClock:
    """Deterministic clock for tests/demo; starts at a fixed instant and can be advanced."""

    def __init__(self, start: datetime) -> None:
        self._current = start

    def now(self) -> datetime:
        return self._current

    def advance(self, days: int = 0, weeks: int = 0) -> None:
        from datetime import timedelta

        self._current = self._current + timedelta(days=days, weeks=weeks)


# --- process-global clock (API wiring; domain/services receive a Clock via DI) ---
_global_clock: Clock | None = None


def get_clock() -> Clock:
    global _global_clock
    if _global_clock is None:
        _global_clock = SystemClock()
    return _global_clock


def set_clock(clock: Clock) -> None:
    """Test/dev hook (e.g. /dev/clock/advance swaps in a FrozenClock)."""
    global _global_clock
    _global_clock = clock
