"""Public surface of the QA feature — the ONLY import other features may use
(PLATFORM-STANDARDS §1 dependency rules; cross-feature use goes through
public.py or platform events)."""

from __future__ import annotations

from hr_assistant.features.qa.schemas import Answer, Citation  # noqa: F401
from hr_assistant.features.qa.service import answer_question as ask  # noqa: F401
