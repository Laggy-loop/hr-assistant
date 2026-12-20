"""Synthetic SignalSource (FR-06): reads the M1 generator's outputs and yields
domain SignalEvents. Flag-respecting: signals disabled in config/signals.yaml
produce NO events (AT-F2-01) — repeat_question/office_presence default OFF
(QUESTIONS.md Q2/Q3, never decided by agents).

ClickUp-shaped tasks (BUILD-SPEC §11): id, name, status, due_date,
date_closed, assignee_pid.
"""

from __future__ import annotations

import json
from datetime import UTC, datetime
from pathlib import Path

from hr_assistant.core.settings import REPO_ROOT, load_tunable
from hr_assistant.features.alerts.domain.entities import SignalEvent
from hr_assistant.features.alerts.ports import SignalSource

GENERATED_DIR = REPO_ROOT / "data" / "synthetic" / "generated"
SIGNAL_FLAGS: dict[str, tuple[str, ...]] = {
    # config/signals.yaml key -> source file(s)/mapping
    "task_slip": ("tasks.jsonl",),
    "checkin_observation": ("checkins.jsonl",),
    "meeting_participation": ("minutes/",),
    "leave": ("leave.jsonl",),  # optional; absent in the synthetic corpus
}
UND_DECIDED_SIGNALS = ("repeat_question", "office_presence")  # flags default OFF (FR-06)


def _signal_enabled(config: dict, signal: str) -> bool:
    return bool((config.get("signals", {}) or {}).get(signal, {}).get("enabled", False))


def _read_jsonl(path: Path) -> list[dict]:
    if not path.exists():
        return []
    return [
        json.loads(line) for line in path.read_text(encoding="utf-8").splitlines() if line.strip()
    ]


def _parse_date(raw: str) -> datetime:
    return datetime.fromisoformat(raw).replace(tzinfo=UTC)


class SyntheticSource(SignalSource):
    """Event source over data/synthetic/generated (M1 generator outputs)."""

    def __init__(self, generated_dir: Path | None = None, config: dict | None = None) -> None:
        # Default: the repo's generated dir; tests pass a tmp corpus explicitly.
        self._dir = Path(generated_dir) if generated_dir else GENERATED_DIR
        self._config = config or load_tunable("signals.yaml")

    def reference_now(self) -> datetime | None:
        """The instant the FROZEN synthetic timeline is observed from
        (`reference_now` in meta.json), or None for a corpus that predates it -
        callers then fall back to the wall clock."""
        meta_path = self._dir / "meta.json"
        if not meta_path.exists():
            return None
        try:
            raw = json.loads(meta_path.read_text(encoding="utf-8")).get("reference_now")
        except (OSError, json.JSONDecodeError):
            return None
        return _parse_date(f"{raw}T00:00:00") if raw else None

    def fetch_events(self, since: datetime | None = None) -> list[SignalEvent]:  # type: ignore[override]
        events: list[SignalEvent] = []
        if _signal_enabled(self._config, "task_slip"):
            events.extend(self._task_slip_events(since))
        if _signal_enabled(self._config, "checkin_observation"):
            events.extend(self._checkin_events(since))
        if _signal_enabled(self._config, "meeting_participation"):
            events.extend(self._participation_events(since))
        # leave signal: optional; no synthetic data file → no events
        return events

    def _task_slip_events(self, since: datetime | None) -> list[SignalEvent]:
        out: list[SignalEvent] = []
        for task in _read_jsonl(self._dir / "tasks.jsonl"):
            closed = _parse_date(task["date_closed"])
            if since and closed < since:
                continue
            slipped = task["status"] == "overdue"
            out.append(
                SignalEvent(
                    pid=task["assignee_pid"],
                    signal="task_slip",
                    source="synthetic",
                    occurred_at=closed,
                    value={"slipped": slipped, "task_id": task["id"]},
                )
            )
        return out

    def _checkin_events(self, since: datetime | None) -> list[SignalEvent]:
        out: list[SignalEvent] = []
        for row in _read_jsonl(self._dir / "checkins.jsonl"):
            occurred = _parse_date(row["week"] + "-1")  # ISO week label → Monday; approx
            if since and occurred < since:
                continue
            out.append(
                SignalEvent(
                    pid=row["pid"],
                    signal="checkin_observation",
                    source="checkin",
                    occurred_at=occurred,
                    value={"observation": row["observation"]},
                )
            )
        return out

    def _participation_events(self, since: datetime | None) -> list[SignalEvent]:
        out: list[SignalEvent] = []
        # Participation counts come from parsing minutes docx (M4 service runs the
        # parser at ingestion time); the generator's people.json provides the roster.
        # Here we read pre-extracted participation jsonl if present.
        for row in _read_jsonl(self._dir / "participation.jsonl"):
            occurred = _parse_date(row["week"] + "-1")
            if since and occurred < since:
                continue
            out.append(
                SignalEvent(
                    pid=row["pid"],
                    signal="meeting_participation",
                    source="minutes",
                    occurred_at=occurred,
                    value={"contributions": row["contributions"]},
                )
            )
        return out


class ClickUpSource(SignalSource):
    """Read-only stub (FR-06): real integration is pilot work; the flag stays
    OFF in the prototype and the source never fetches (returns empty + note)."""

    def __init__(self, config: dict | None = None) -> None:
        self._config = config or load_tunable("signals.yaml")

    def fetch_events(self, since: datetime | None = None) -> list[SignalEvent]:  # type: ignore[override]
        # Read-only stub per BUILD-SPEC §5 F2: no network in the prototype.
        # Rate-limit/endpoint details TBD from official docs (QUESTIONS.md T-item).
        return []
