"""Pure tier assignment (FR-10) and the suggested three-level response.

Tier from role/sensitivity (BUILD-SPEC §5 F2 / PRD جدول الف/ب/ج):
  A = new non-critical hire (suggest knowledge capture)
  B = team member (suggest workload relief + conversation)
  C = manager (HR routine + private/formal meetings; HR confirmation required
      before the manager sees it → status pending_hr)
"""

from __future__ import annotations

from typing import Literal

Tier = Literal["A", "B", "C"]

SUGGESTED_RESPONSE_FA: dict[Tier, str] = {
    "A": "ثبت دانش و اطلاعات او پیش از هر اقدام؛ ارتباط کاری طبیعی حفظ شود.",
    "B": "سبک‌تر شدن بار کاری از جاهای دیگر + گفت‌وگوی حمایتی با او.",
    "C": "برنامه‌های روتین منابع انسانی + جلسه‌ی خصوصی و رسمی؛ تأیید منابع انسانی پیش از نمایش به مدیر لازم است.",
}


def tier_for(role: str, sensitivity: str, weeks_on_board: int) -> Tier:
    """Tier assignment — pure rule (FR-10 / AT-F2-06)."""
    if role == "manager":
        return "C"
    if weeks_on_board <= 8 and sensitivity == "low":
        return "A"
    return "B"
