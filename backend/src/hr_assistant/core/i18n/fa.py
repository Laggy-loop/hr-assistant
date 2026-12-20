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
    # AGENTS.md hard rule 6: a display name must never reach a model (422)
    "privacy_violation_title_fa": (
        "پرسش یا محتوای پاسخ شامل نام همکاران است؛ لطفاً بدون نام شخص بپرسید."
    ),
    # the model provider answered 402 / insufficient quota: an account problem
    "llm_quota_exceeded_fa": (
        "اعتبار یا سهمیه‌ی حساب مدل زبانی تمام شده است؛ حساب سرویس مدل را بررسی کنید."
    ),
    # checkin graph (FR-09): the assistant asks the manager weekly
    "checkin_question_fa": "این هفته وضعیت کار و حال و روز {name} چطور بود؟ (یک مشاهده‌ی کوتاه)",
    # FR-15: transparency notice (hybrid model)
    "notice_title_fa": "درباره‌ی دستیار منابع انسانی",
    "notice_body_fa": (
        "این دستیار برای حمایت از شما و پاسخ‌گویی سریع به پرسش‌های منابع انسانی وجود دارد. "
        "از دسته‌داده‌های مشخصی درباره‌ی کار شما استفاده می‌کند (فهرست در صفحه‌ی «دسته‌داده‌های من»). "
        "هیچ تصمیم خودکاری درباره‌ی شما گرفته نمی‌شود؛ هشدارهای حمایتی فقط برای مدیر و منابع انسانی است "
        "و به شما نمایش داده نمی‌شود."
    ),
    "notice_no_automated_fa": "هیچ تصمیم خودکاری درباره‌ی استخدام، حقوق یا خروج گرفته نمی‌شود.",
    "data_categories_note_fa": (
        "این فهرست، دسته‌داده‌هایی است که سامانه درباره‌ی شما استفاده می‌کند؛ "
        "محتوای هشدارها به شما نمایش داده نمی‌شود."
    ),
}
