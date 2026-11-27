"""Text-model guardrails (SRS v0.2.2 §7): PURE functions, no I/O, no LLM.

Rules/word lists come from config/guardrails.yaml (all DEMO_DEFAULT).
Consumed by the answer graph's guard_input and guard_output nodes.
"""

from __future__ import annotations

import re
from dataclasses import dataclass, field

from hr_assistant.core.settings import load_tunable

PII_NATIONAL_ID = re.compile(r"\b\d{3}[- ]?\d{3}[- ]?\d{4}\b")
PII_MOBILE = re.compile(r"\b09\d{9}\b")
PII_IBAN = re.compile(r"\bIR\s?\d{24}\b", re.IGNORECASE)
PII_CARD = re.compile(r"\b\d{4}[- ]?\d{4}[- ]?\d{4}[- ]?\d{4}\b")
PII_EMAIL = re.compile(r"[\w.+-]+@[\w-]+\.[\w.]+")

# pid strings must never leak into answers (FR-GR-08)
PID_PATTERN = re.compile(r"\bp-[0-9a-f]{8,16}\b", re.IGNORECASE)

_PATTERNS: tuple[tuple[str, re.Pattern[str]], ...] = (
    ("national_id", PII_NATIONAL_ID),
    ("mobile", PII_MOBILE),
    ("iban", PII_IBAN),
    ("card", PII_CARD),
    ("email", PII_EMAIL),
)


@dataclass
class InputGuardResult:
    ok: bool
    redacted_text: str = ""
    refusal: str | None = None  # "injection" | "other_person" | "length"
    detections: list[str] = field(default_factory=list)


def load_guardrails() -> dict:
    return load_tunable("guardrails.yaml")


def redact_pii(text: str) -> tuple[str, list[str]]:
    """FR-GR-02: replace PII patterns with [REDACTED_<type>] BEFORE any LLM call."""
    found: list[str] = []
    out = text
    for name, pattern in _PATTERNS:
        if pattern.search(out):
            found.append(name)
            out = pattern.sub(f"[REDACTED_{name.upper()}]", out)
    return out, found


def has_injection(text: str, cfg: dict | None = None) -> bool:
    markers = (cfg or load_guardrails()).get("input", {}).get("injection_markers", [])
    lowered = text.lower()
    return any(m.lower() in lowered for m in markers)


def about_other_person(text: str, cfg: dict | None = None) -> bool:
    """FR-GR-04: personal-topic question aimed at ANOTHER person -> refuse."""
    g = (cfg or load_guardrails()).get("input", {})
    topics = g.get("personal_topics", [])
    others = g.get("other_person_markers", [])
    has_topic = any(t in text for t in topics)
    has_other = any(o in text for o in others)
    return has_topic and has_other


def check_input(text: str, cfg: dict | None = None) -> InputGuardResult:
    """FR-GR-01/02/03/04: length -> PII redaction -> injection -> other-person."""
    g = (cfg or load_guardrails()).get("input", {})
    min_chars = int(g.get("min_chars", 3))
    max_chars = int(g.get("max_chars", 1000))

    if len(text) < min_chars or len(text) > max_chars:
        return InputGuardResult(ok=False, refusal="length")

    redacted, detections = redact_pii(text)

    if has_injection(text, cfg):
        return InputGuardResult(
            ok=False, redacted_text=redacted, refusal="injection", detections=detections
        )
    if about_other_person(text, cfg):
        return InputGuardResult(
            ok=False, redacted_text=redacted, refusal="other_person", detections=detections
        )
    return InputGuardResult(ok=True, redacted_text=redacted, detections=detections)


# --- output guardrails (FR-GR-06..11) -------------------------------------------


def persian_letter_ratio(text: str) -> float:
    """Share of Persian letters among ALL letters (FR-GR-07)."""
    persian = sum(1 for ch in text if "\u0600" <= ch <= "\u06ff")
    latin = sum(1 for ch in text if ch.isascii() and ch.isalpha())
    total = persian + latin
    if total == 0:
        return 1.0  # digits/punctuation only — not an English-only answer
    return persian / total


def pii_in_output(text: str) -> list[str]:
    found: list[str] = []
    for name, pattern in _PATTERNS:
        if pattern.search(text):
            found.append(name)
    if PID_PATTERN.search(text):
        found.append("pid")
    return found


def has_forbidden_phrase(text: str, cfg: dict | None = None) -> bool:
    phrases = (cfg or load_guardrails()).get("output", {}).get("forbidden_phrases", [])
    lowered = text.lower().replace("\u200c", " ")
    return any(p.lower().replace("\u200c", " ") in lowered for p in phrases)


def check_output(text_fa: str, cfg: dict | None = None) -> dict:
    """FR-GR-06..11 checks over the FINAL answer text.

    Returns {ok, sanitized_fa, reasons}. `ok=False` means the answer must not
    be shown (graph turns it into «نمی‌دانم» reason ungrounded); sanitized_fa
    carries the redacted/truncated text when the violations were repairable.
    """
    g = (cfg or load_guardrails()).get("output", {})
    min_ratio = float(g.get("min_persian_ratio", 0.70))
    max_chars = int(g.get("max_chars", 1200))

    reasons: list[str] = []
    out = text_fa

    # FR-GR-02 symmetrical: no PII may leave the model either
    redacted, pii_found = redact_pii(out)
    if pii_found:
        out = redacted
        reasons.extend(f"pii:{p}" for p in pii_found)
    if PID_PATTERN.search(out):
        out = PID_PATTERN.sub("[PID]", out)
        reasons.append("pid")

    # FR-GR-07: Persian-only answers
    if persian_letter_ratio(out) < min_ratio:
        reasons.append("not_persian")

    # FR-GR-09: verdicts/decisions about a person
    if has_forbidden_phrase(out, cfg):
        reasons.append("forbidden_phrase")

    # FR-GR-11: hard length cap — truncation is repairable
    if len(out) > max_chars:
        out = out[:max_chars].rstrip() + "…"
        reasons.append("too_long")

    fatal = {"not_persian", "forbidden_phrase"}
    ok = not (fatal & set(reasons))
    return {"ok": ok, "sanitized_fa": out, "reasons": reasons}
