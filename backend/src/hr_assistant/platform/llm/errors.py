"""Typed LLM errors (SRS v0.2.2 §2.2 FR-LLM-08, fixes D4).

All inherit AppError so the API returns problem-details with status 502/503/504
and a Persian title from core/i18n/fa.py - never a bare 500.
"""

from __future__ import annotations

from hr_assistant.core.errors import AppError
from hr_assistant.core.i18n.fa import MESSAGES_FA


class LLMAuthError(AppError):
    """401/403 from the provider - the API key is wrong or expired."""

    code = "llm_auth"
    title = "کلید دسترسی به مدل زبانی نامعتبر است"
    status = 502


class LLMModelNotFound(AppError):
    """404 or unknown model id."""

    code = "llm_model_not_found"
    title = "مدل زبانی موردنظر یافت نشد"
    status = 502


class LLMRateLimited(AppError):
    """429 from the provider."""

    code = "llm_rate_limited"
    title = "محدودیت نرخ فراخوانی مدل زبانی؛ کمی بعد تلاش کنید"
    status = 503


class LLMQuotaExceeded(AppError):
    """The provider refused the call for a billing reason: HTTP 402, or a 429
    whose body says the quota is exhausted. Not a model failure - the account
    needs credit - so it must not be reported as an unreadable answer."""

    code = "llm_quota_exceeded"
    title = MESSAGES_FA["llm_quota_exceeded_fa"]
    status = 503


class LLMTimeout(AppError):
    """Provider timeout (LLM_TIMEOUT_S exceeded)."""

    code = "llm_timeout"
    title = "پاسخ مدل زبانی بیش از حد طول کشید"
    status = 504


class LLMUnavailable(AppError):
    """5xx / network / connection errors from the provider."""

    code = "llm_unavailable"
    title = "سرویس مدل زبانی در دسترس نیست"
    status = 502


class LLMBadOutput(AppError):
    """Empty or unparseable output after all structured-output modes."""

    code = "llm_bad_output"
    title = "پاسخ مدل زبانی قابل تفسیر نبود"
    status = 502


class LLMNotConfigured(AppError):
    """LLM_PROVIDER is empty/unknown outside the test env (AT-LLM-02)."""

    code = "llm_not_configured"
    title = "مدل زبانی پیکربندی نشده است"
    status = 503


class LLMPrivacyViolation(AppError):
    """A registered display name would reach the provider (AGENTS.md hard rule 6).

    Not a provider failure: the provider was never contacted. The request cannot
    be answered safely as asked, hence 422 instead of the 502/503/504 family."""

    code = "llm_privacy_violation"
    title = MESSAGES_FA["privacy_violation_title_fa"]
    status = 422
