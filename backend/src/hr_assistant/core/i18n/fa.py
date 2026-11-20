"""Server-side Persian user-facing strings.

Rule (AGENTS.md): Persian text lives ONLY here and frontend/src/i18n/fa.ts.
Codes are English; values are Persian.
"""

MESSAGES_FA: dict[str, str] = {
    "health_ok": "سامانه فعال است",
    # FR-04: out-of-corpus questions
    "unknown_answer": (
        "نمی‌دانم؛ این پرسش در آیین‌نامه‌های موجود پاسخ ندارد. "
        "پرسش شما ثبت شد و به کارشناس منابع انسانی ارجاع داده می‌شود."
    ),
    # FR-05: personal answers (synthetic demo values — labeled as such)
    "personal_prefix_fa": "پاسخ شخصی (داده‌ی نمایشی، نه مقدار واقعی): ",
    "personal_unavailable_fa": (
        "برای شما پرونده‌ی شخصی ثبت نشده است؛ برای پیگیری با «{contact}» تماس بگیرید."
    ),
    "personal_balance_template_fa": "مانده‌ی مرخصی استحقاقی شما {days} روز است.",
    # escalation summary template (shown to HR)
    "escalation_summary_template_fa": "پرسش بی‌پاسخ: «{question}» — نیازمند پاسخ کارشناس انسانی.",
    # POST /chat when no LLM provider is configured
    "llm_not_configured_fa": "مدل زبانی تنظیم نشده است؛ کلید و شناسه‌ی مدل را در فایل .env قرار دهید.",
}
