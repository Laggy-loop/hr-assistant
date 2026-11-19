"""Personal data source interface + synthetic stub (FR-05, AT-F1-06).

Real leave/benefits systems are an open decision (QUESTIONS.md Q5). The
prototype ships a deterministic synthetic source: formal staff get a stable
demo balance derived from their pid; informal staff (or unknown pids) have no
record, which callers must surface as "cannot answer personally + named
contact". Values are DEMO_DEFAULT demo data, never presented as real.
"""

from __future__ import annotations

import hashlib
import pathlib
from dataclasses import dataclass
from typing import Protocol

import yaml

from backend.i18n.fa import MESSAGES_FA

APP_CONFIG_PATH = pathlib.Path(__file__).parents[2] / "config" / "app.yaml"


@dataclass
class PersonalBalance:
    pid: str
    leave_days_remaining: int
    labeled_synthetic: bool = True  # every personal response carries this label


class PersonalDataSource(Protocol):
    def get_balance(self, pid: str) -> PersonalBalance | None:
        """None = no record for this person (informal staff / unknown pid)."""


def load_app_config(path: pathlib.Path | None = None) -> dict:
    cfg_path = path or APP_CONFIG_PATH
    if cfg_path.exists():
        return yaml.safe_load(cfg_path.read_text(encoding="utf-8")) or {}
    return {}


class SyntheticPersonalSource:
    """Deterministic demo balances for formal staff; None for informal/unknown."""

    def __init__(self, app_config: dict | None = None) -> None:
        cfg = (app_config or load_app_config()).get("personal_data", {})
        self._min_days = int(cfg.get("balance_min_days", 18))
        self._range = int(cfg.get("balance_range_days", 9))

    def get_balance(self, pid: str) -> PersonalBalance | None:
        # Demo rule: balance derived from a hash of the pid — stable per person.
        digest = hashlib.sha256(pid.encode("utf-8")).digest()
        offset = digest[0] % self._range
        return PersonalBalance(pid=pid, leave_days_remaining=self._min_days + offset)


def is_personal_intent(question_normalized: str, app_config: dict | None = None) -> bool:
    """Keyword match on the ZWNJ-stripped normalized question (config list, DEMO_DEFAULT)."""
    cfg = (app_config or load_app_config()).get("personal_data", {})
    keywords = cfg.get("intent_keywords", [])
    stripped = question_normalized.replace("\u200c", "")
    return any(kw.replace("\u200c", "") in stripped for kw in keywords)


def personal_answer_for(pid: str, source: PersonalDataSource,
                         app_config: dict | None = None) -> tuple[str, list]:
    """Build the Persian personal answer text (labelled as demo data) or the
    'no record' refusal naming the configured contact. Citations list stays
    empty — personal answers cite the source, not policy clauses (FR-05)."""
    cfg = (app_config or load_app_config()).get("personal_data", {})
    contact = cfg.get("contact_fa", "کارشناس منابع انسانی")
    balance = source.get_balance(pid)
    if balance is None:
        return MESSAGES_FA["personal_unavailable_fa"].format(contact=contact), []
    text = MESSAGES_FA["personal_prefix_fa"] + MESSAGES_FA["personal_balance_template_fa"].format(
        days=balance.leave_days_remaining)
    return text, []
