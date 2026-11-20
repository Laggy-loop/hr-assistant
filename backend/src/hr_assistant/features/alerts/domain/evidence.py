"""Evidence assembly (FR-09): structured evidence + LLM explanation constraints.

Rules enforced here (AT-F2-05):
- evidence items carry signal, window, machine-readable description, baseline
  confidence — nothing else;
- explanations are generated from THIS structure only;
- a verdict blocklist rejects any explanation that asserts the person will
  leave/quit (BUILD-SPEC §15 "no verdict language").
"""

from __future__ import annotations

from datetime import date
from typing import Literal

from pydantic import BaseModel, Field

Signal = Literal["task_slip", "meeting_participation", "checkin_observation", "leave"]

# Verdict phrases (Persian) that must NEVER appear in an explanation (AT-F2-05).
VERDICT_BLOCKLIST_FA: tuple[str, ...] = (
    "می‌رود",
    "خواهد رفت",
    "استعفا",
    "ترک سازمان",
    "ترک شرکت",
    "جدا می‌شود",
    "قصد رفتن",
    "ریزش",
    "قطعاً",
    "حتماً رفتن",
    "will leave",
    "will quit",
    "resign",
)


class EvidenceItem(BaseModel):
    """One deviation fact (shape per BUILD-SPEC §6)."""

    signal: Signal
    window: tuple[date, date]
    description_en: str  # machine-readable summary, e.g. "participation well below own baseline for sustained period"
    baseline_confidence: Literal["low", "medium", "high"]


class AlertDraft(BaseModel):
    """Everything the LLM explanation is allowed to see (pid-pseudonymous)."""

    alert_id: str
    pid: str
    tier: Literal["A", "B", "C"]
    evidence: list[EvidenceItem] = Field(default_factory=list)
    suggested_response_fa: str


def has_verdict_language(text: str) -> str | None:
    """Return the offending phrase if `text` asserts a verdict, else None."""
    lowered = text.lower()
    for phrase in VERDICT_BLOCKLIST_FA:
        if phrase.lower() in lowered:
            return phrase
    return None


def explanation_prompt(draft: AlertDraft) -> str:
    """English system prompt for the explanation LLM call (AGENTS.md: prompts in
    English, output Persian). The model may only restate the evidence."""
    evidence_lines = "\n".join(
        f"- signal={e.signal}, window={e.window[0].isoformat()}..{e.window[1].isoformat()}, "
        f"description={e.description_en}, baseline_confidence={e.baseline_confidence}"
        for e in draft.evidence
    )
    return (
        "You write a short Persian explanation for a support-oriented HR alert.\n"
        "STRICT RULES:\n"
        "1. Use ONLY the facts listed below. Do not add claims, causes, or predictions.\n"
        "2. Never state or imply the person will leave/quit (no verdict language).\n"
        "3. Tone is supportive and neutral; this is conversation support, not judgment.\n"
        "4. 2-4 sentences in Persian.\n\n"
        f"Alert tier: {draft.tier}\n"
        f"Suggested response (Persian, may be quoted): {draft.suggested_response_fa}\n"
        f"Deviations vs the person's OWN baseline:\n{evidence_lines}"
    )
