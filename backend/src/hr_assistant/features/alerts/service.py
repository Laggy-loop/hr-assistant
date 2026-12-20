"""F2 recompute pipeline (BUILD-SPEC §6, FR-06..FR-11; AT-F2-01..08).

Flow (pure domain calls + adapter I/O, all thresholds DEMO_DEFAULT):
  sources (flag-respecting) → weekly features → per-person robust baselines
  (earlier windows only) → one-sided robust-z + CUSUM over the evaluation
  windows → sustained & multi-signal combination → tier (FR-10) → LLM
  explanation from structured evidence ONLY (FR-09, verdict-blocklisted) →
  persist signal_event/baseline/alert rows → view/feedback (M5).

Decisions implemented here (documented, not silently):
- low-confidence baselines never alert (AT-F2-03 variant "no alert");
- deviation signal = CUSUM drift over the evaluation windows OR all-K-windows
  robust-z deviation;
- degenerate (flat) baselines get a relative scale floor so real drift is
  detectable (DEMO_DEFAULT ratios in config).
"""

from __future__ import annotations

from collections import defaultdict
from collections.abc import Sequence
from datetime import UTC, datetime, timedelta
from pathlib import Path
from typing import Any, cast

from sqlalchemy import select
from sqlalchemy.engine import Engine
from sqlalchemy.orm import Session

from hr_assistant.core.clock import Clock
from hr_assistant.features.alerts.adapters.synthetic_source import SyntheticSource
from hr_assistant.features.alerts.domain import statistics as stats
from hr_assistant.features.alerts.domain.entities import (
    BaselineEstimate,
    Deviation,
    Signal,
    SignalEvent,
    WeeklyFeature,
)
from hr_assistant.features.alerts.domain.evidence import (
    AlertDraft,
    EvidenceItem,
    explanation_prompt,
    has_verdict_language,
)
from hr_assistant.features.alerts.domain.tiering import SUGGESTED_RESPONSE_FA, tier_for
from hr_assistant.features.alerts.ports import SignalSource

_AGGREGATORS = {
    "slip_rate",
    "count",
    "concerning_count",
}


def _load_config() -> dict:
    from hr_assistant.core.settings import load_tunable

    return load_tunable("signals.yaml")


def weekly_features(events: Sequence[SignalEvent], cfg: dict) -> list[WeeklyFeature]:
    """Aggregate events into weekly features per person+signal (FR-06/§6 step 2)."""
    signal_cfg = cfg.get("signals", {})
    buckets: dict[tuple[str, str, datetime], list[dict]] = defaultdict(list)
    for event in events:
        spec = signal_cfg.get(event.signal, {})
        if not spec.get("enabled", False):
            continue  # AT-F2-01: disabled flags produce no features
        week_start = (event.occurred_at - timedelta(days=event.occurred_at.weekday())).replace(
            hour=0, minute=0, second=0, microsecond=0
        )
        buckets[(event.pid, event.signal, week_start)].append(event.value)

    features: list[WeeklyFeature] = []
    for (pid, signal, week_start), values in sorted(buckets.items()):
        aggregate = signal_cfg.get(signal, {}).get("aggregate", "count")
        if aggregate == "slip_rate":
            slipped = sum(1 for v in values if v.get("slipped"))
            value = slipped / len(values) if values else 0.0
        elif aggregate == "concerning_count":
            value = float(sum(1 for v in values if v.get("observation") == "concerning"))
        else:  # "count"
            if signal == "meeting_participation":
                value = float(sum(int(v.get("contributions", 0)) for v in values))
            else:
                value = float(len(values))
        features.append(
            WeeklyFeature(pid=pid, signal=cast(Signal, signal), week_start=week_start, value=value)
        )
    return features


def _baseline_scale(center: float, mad_scale: float, cfg: dict) -> float:
    baseline_cfg = cfg.get("baseline", {})
    floor_ratio = float(baseline_cfg.get("scale_floor_ratio", 0.15))
    floor_min = float(baseline_cfg.get("scale_floor_min", 0.05))
    return max(mad_scale, abs(center) * floor_ratio, floor_min)


def baselines_for(
    features: Sequence[WeeklyFeature], cfg: dict, k_eval: int
) -> dict[tuple[str, str], BaselineEstimate]:
    """Robust baseline per person+signal from the PRE-evaluation windows (FR-07)."""
    bcfg = cfg.get("baseline", {})
    window = int(bcfg.get("method_window", 0)) or None  # None = all earlier windows
    by_key: dict[tuple[str, str], list[tuple[datetime, float]]] = defaultdict(list)
    for f in features:
        by_key[(f.pid, f.signal)].append((f.week_start, f.value))

    out: dict[tuple[str, str], BaselineEstimate] = {}
    for (pid, signal), series in by_key.items():
        series.sort(key=lambda pair: pair[0])
        earlier = [v for _, v in series[:-k_eval]] if len(series) > k_eval else []
        history = earlier if earlier else [v for _, v in series]
        center, mad = stats.rolling_median_mad(history, window or len(history))
        scale = _baseline_scale(center, mad, cfg)
        out[(pid, signal)] = BaselineEstimate(
            pid=pid,
            signal=cast(Signal, signal),
            center=center,
            scale=scale,
            confidence=stats.confidence_for(len(history)),
            history_len=len(history),
        )
    return out


def deviations_for(
    features: Sequence[WeeklyFeature],
    baselines: dict[tuple[str, str], BaselineEstimate],
    cfg: dict,
    k_eval: int,
) -> list[Deviation]:
    """One-sided robust-z + CUSUM over the evaluation windows (FR-08)."""
    dcfg = cfg.get("deviation", {})
    z_threshold = float(dcfg.get("robust_z_threshold", 3.0))
    by_key: dict[tuple[str, str], list[WeeklyFeature]] = defaultdict(list)
    for f in features:
        by_key[(f.pid, f.signal)].append(f)

    out: list[Deviation] = []
    for (pid, signal), fs in by_key.items():
        fs.sort(key=lambda f: f.week_start)
        baseline = baselines.get((pid, signal))
        if baseline is None:
            continue
        spec = cfg.get("signals", {}).get(signal, {})
        direction = spec.get("direction", "down")
        evaluation = fs[-k_eval:]
        for f in evaluation:
            z = stats.robust_z(f.value, baseline.center, baseline.scale)
            deviated = z <= -z_threshold if direction == "down" else z >= z_threshold
            out.append(
                Deviation(
                    pid=pid,
                    signal=cast(Signal, signal),
                    week_start=f.week_start,
                    value=f.value,
                    robust_z=z,
                    deviated=deviated,
                    cusum_drifting=False,
                    baseline_confidence=baseline.confidence,
                )
            )
        # CUSUM over the evaluation window-span (gradual drift, FR-08)
        values = [f.value for f in evaluation]
        drifting, _ = stats.cusum(
            values,
            baseline.center,
            baseline.scale,
            k=float(dcfg.get("cusum_k", 0.5)),
            h=float(dcfg.get("cusum_h", 5.0)),
            direction=direction,
        )
        if drifting:
            for d in out:
                if d.pid == pid and d.signal == signal:
                    d.cusum_drifting = True
    return out


def _signal_deviating(
    deviations: Sequence[Deviation], pid: str, signal: str, k_sustained: int
) -> bool:
    """A signal counts when CUSUM drifted OR the last k_sustained windows all deviated."""
    ds = [d for d in deviations if d.pid == pid and d.signal == signal]
    if not ds:
        return False
    if any(d.cusum_drifting for d in ds):
        return True
    last = ds[-k_sustained:]
    return len(last) == k_sustained and all(d.deviated for d in last)


def _week_end(dt: datetime) -> datetime:
    return dt + timedelta(days=6, hours=23, minutes=59)


class RecomputeResult(dict):
    """dict with friendly keys (JSON-serializable API payload)."""


def recompute_alerts(
    engine: Engine,
    adapter: Any,
    source: SignalSource | None = None,
    clock: Clock | None = None,
    generated_dir: Path | None = None,
) -> RecomputeResult:
    """Full F2 recompute: events → features → baselines → deviations → alerts."""
    cfg = _load_config()
    wcfg = cfg.get("windows", {})
    k_eval = int(wcfg.get("evaluation_windows", 3))
    k_sustained = int(wcfg.get("sustained_windows", 3))
    min_signals = int(cfg.get("combination", {}).get("min_signals", 2))
    min_confidence = str(cfg.get("baseline", {}).get("min_confidence_to_alert", "medium"))
    confidence_rank = {"low": 0, "medium": 1, "high": 2}

    source = source or SyntheticSource(config=cfg, generated_dir=generated_dir)
    # "now" for the signals: an injected clock wins; the FROZEN synthetic
    # timeline is observed as of its own reference date (meta.json), never as
    # of the wall clock - otherwise a "new hire" silently stops being new as
    # the calendar moves on. Any other source uses the system clock.
    reference = source.reference_now() if isinstance(source, SyntheticSource) else None
    if clock is not None:
        now = clock.now()
    elif reference is not None:
        now = reference
    else:
        now = _SystemClockAdapter().now()
    events = list(source.fetch_events())
    if isinstance(source, SyntheticSource):
        # Minutes ingestion (FR-12): parse docx -> contribution events. Only for
        # the synthetic pipeline; custom sources bring their own participation data.
        minutes_events = _ingest_synthetic_minutes(engine, adapter, cfg, generated_dir)
        events.extend(minutes_events)

    with Session(engine) as s:
        _persist_events(s, events)
        s.commit()

    features = weekly_features(events, cfg)
    baselines = baselines_for(features, cfg, k_eval)
    deviations = deviations_for(features, baselines, cfg, k_eval)
    _persist_baselines(engine, baselines)

    pids = sorted({f.pid for f in features})
    created: list[dict[str, Any]] = []
    with Session(engine) as s:
        people = {p.pid: p for p in s.execute(select_from_person()).scalars().all()}
        for pid in pids:
            person = people.get(pid)
            if person is None:
                continue
            deviating = [
                (pid, sig)
                for (p, sig) in {(d.pid, d.signal) for d in deviations}
                if p == pid and _signal_deviating(deviations, pid, sig, k_sustained)
            ]
            # baseline confidence gate (AT-F2-03): low-confidence baselines never alert
            confidences = [
                baselines[(pid, sig)].confidence
                for (_, sig) in deviating
                if (pid, sig) in baselines
            ]
            if len(deviating) < min_signals:
                continue  # AT-F2-04: single-signal (or none) → no alert
            if any(
                confidence_rank.get(c, 0) < confidence_rank.get(min_confidence, 1)
                for c in confidences
            ):
                continue

            weeks_on_board = 0
            if person.start_date is not None:
                weeks_on_board = max(0, (now.date() - person.start_date).days // 7)
            tier = tier_for(person.role, person.sensitivity, weeks_on_board)

            evidence: list[EvidenceItem] = []
            last_week: datetime | None = None
            for _, sig in sorted(deviating):
                ds = [d for d in deviations if d.pid == pid and d.signal == sig]
                ds.sort(key=lambda d: d.week_start)
                baseline = baselines[(pid, sig)]
                last_week = ds[-1].week_start
                direction = cfg.get("signals", {}).get(sig, {}).get("direction", "down")
                phrase = {
                    (
                        "task_slip",
                        "up",
                    ): "small-task slip rate well above own baseline for sustained period",
                    (
                        "meeting_participation",
                        "down",
                    ): "participation well below own baseline for sustained period",
                    (
                        "checkin_observation",
                        "up",
                    ): "concerning manager observations above own baseline for sustained period",
                    ("leave", "down"): "leave pattern below own baseline for sustained period",
                }.get((sig, direction), f"{sig} beyond own baseline for sustained period")
                evidence.append(
                    EvidenceItem(
                        signal=sig,
                        window=(ds[0].week_start.date(), _week_end(ds[-1].week_start).date()),
                        description_en=phrase,
                        baseline_confidence=baseline.confidence,
                    )
                )

            window_end = (
                _week_end(last_week).date().isoformat() if last_week else now.date().isoformat()
            )
            alert_id = deterministic_alert_id(pid, window_end)
            if s.get(AlertModel, alert_id) is not None:
                continue  # idempotent recompute: same person+window already alerted

            draft = AlertDraft(
                alert_id=alert_id,
                pid=pid,
                tier=tier,
                evidence=evidence,
                suggested_response_fa=SUGGESTED_RESPONSE_FA[tier],
            )
            explanation = build_explanation(adapter, draft, cfg)
            status = "pending_hr" if tier == "C" else "visible"

            s.add(
                AlertModel(
                    alert_id=alert_id,
                    pid=pid,
                    tier=tier,
                    evidence=[e.model_dump(mode="json") for e in evidence],
                    explanation_fa=explanation,
                    suggested_response_fa=draft.suggested_response_fa,
                    status=status,
                )
            )
            created.append(
                {
                    "alert_id": alert_id,
                    "pid": pid,
                    "tier": tier,
                    "status": status,
                    "signals": [sig for (_, sig) in sorted(deviating)],
                    "explanation_fa": explanation,
                }
            )
        s.commit()
    return RecomputeResult(created_alerts=len(created), alerts=created)


def build_explanation(adapter: Any, draft: AlertDraft, cfg: dict) -> str:
    """LLM explanation from structured evidence ONLY (FR-09) with a deterministic
    evidence-restating fallback (used when no LLM is configured or the reply
    fails the verdict blocklist — AT-F2-05)."""
    fallback = fallback_explanation_fa(draft)
    if not cfg.get("alerts", {}).get("verdict_blocklist", True):
        return fallback
    try:
        raw = adapter.chat(
            [
                {"role": "system", "content": explanation_prompt(draft)},
                {"role": "user", "content": "Write the Persian explanation now."},
            ],
            schema={
                "type": "object",
                "properties": {"explanation_fa": {"type": "string"}},
                "required": ["explanation_fa"],
            },
        )
        from hr_assistant.platform.llm.parsing import parse_structured

        text = str(parse_structured(raw).get("explanation_fa", "")).strip()
        if not text or has_verdict_language(text):
            return fallback
        return text
    except Exception:  # noqa: BLE001 — explanation is best-effort; fallback always valid
        return fallback


def fallback_explanation_fa(draft: AlertDraft) -> str:
    """Deterministic Persian explanation restating ONLY the evidence (AT-F2-05)."""
    signals_fa = {
        "task_slip": "عقب افتادن تسک‌های کوچک",
        "meeting_participation": "کم‌تر شدن مشارکت در جلسات",
        "checkin_observation": "مشاهدات نگران‌کننده‌ی مدیر",
        "leave": "الگوی مرخصی",
    }
    conf_fa = {"low": "پایین", "medium": "متوسط", "high": "بالا"}
    parts: list[str] = []
    for e in draft.evidence:
        parts.append(
            f"{signals_fa.get(e.signal, e.signal)} در بازه‌ی {e.window[0].isoformat()} تا "
            f"{e.window[1].isoformat()} نسبت به خط مبنای خودِ فرد منحرف شده است "
            f"(اطمینان خط مبنا: {conf_fa.get(e.baseline_confidence, e.baseline_confidence)})"
        )
    body = "؛ ".join(parts) if parts else "انحراف پایدار ثبت شد"
    return f"{body}. این هشدار فقط مجموعه‌ای از شواهد برای گفت‌وگوی حمایتی است و هیچ حکمی درباره‌ی آدم‌ها ندارد."


def deterministic_alert_id(pid: str, window_end_iso: str) -> str:
    import hashlib

    digest = hashlib.sha256(f"{pid}|{window_end_iso}".encode()).hexdigest()
    return f"al-{digest[:12]}"


def _ingest_synthetic_minutes(
    engine: Engine, adapter: Any, cfg: dict, generated_dir: Path | None = None
) -> list[SignalEvent]:
    """Parse data/synthetic/generated/minutes (roster from people.json)."""
    import json as _json

    from hr_assistant.core.settings import REPO_ROOT
    from hr_assistant.features.alerts.adapters.minutes_ingest import ingest_minutes_corpus

    generated = (
        Path(generated_dir) if generated_dir else (REPO_ROOT / "data" / "synthetic" / "generated")
    )
    people_path = generated / "people.json"
    minutes_dir = generated / "minutes"
    if not people_path.exists() or not minutes_dir.exists():
        return []
    people = _json.loads(people_path.read_text(encoding="utf-8"))
    try:
        return ingest_minutes_corpus(minutes_dir, engine, adapter, people)
    except ValueError:
        # Unparseable minutes must not silently break recompute (AT-F2-08
        # rejection path is covered by dedicated tests); skip this round.
        return []


def _persist_events(s: Session, events: Sequence[SignalEvent]) -> None:
    from hr_assistant.platform.db.models import SignalEvent as SignalEventRow

    existing = {
        (row.pid, row.type, row.occurred_at)
        for row in s.execute(select(SignalEventRow)).scalars().all()
    }
    for event in events:
        if (event.pid, event.signal, event.occurred_at) in existing:
            continue
        s.add(
            SignalEventRow(
                pid=event.pid,
                type=event.signal,
                source=event.source,
                occurred_at=event.occurred_at,
                value=event.value,
            )
        )


def _persist_baselines(engine: Engine, baselines: dict[tuple[str, str], BaselineEstimate]) -> None:
    from datetime import UTC

    from hr_assistant.platform.db.models import Baseline as BaselineRow

    with Session(engine) as s:
        for (pid, signal), b in baselines.items():
            row = s.execute(
                select(BaselineRow).where(BaselineRow.pid == pid, BaselineRow.signal_type == signal)
            ).scalar_one_or_none()
            params = {"method": "rolling_median_mad", "center": b.center, "scale": b.scale}
            if row is None:
                s.add(
                    BaselineRow(pid=pid, signal_type=signal, params=params, confidence=b.confidence)
                )
            else:
                row.params = params
                row.confidence = b.confidence
                row.updated_at = datetime.now(UTC)
        s.commit()


def select_from_person() -> Any:
    from hr_assistant.platform.db.models import Person

    return select(Person)


# Imported late to keep the top of the file focused on domain flow:
from hr_assistant.platform.db.models import Alert as AlertModel  # noqa: E402


class _SystemClockAdapter:
    """Default clock when none injected (API wiring passes a Clock)."""

    def now(self) -> datetime:
        return datetime.now(UTC)


def persist_checkin(
    engine: Engine,
    manager_pid: str,
    pid: str,
    week: str,
    observation: str,
    note: str | None,
    now: datetime,
) -> None:
    """Persist one manager check-in observation (FR-09, checkin_graph M6)."""
    from sqlalchemy.orm import Session

    from hr_assistant.platform.db.models import Checkin

    with Session(engine) as s:
        s.add(
            Checkin(
                manager_pid=manager_pid,
                pid=pid,
                observation=observation,
                note=note,
                week=week,
                created_at=now,
            )
        )
        s.commit()
