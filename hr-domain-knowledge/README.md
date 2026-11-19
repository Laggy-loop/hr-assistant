# پک دانشِ حوزه‌ای منابع انسانی — دستیار هوشمند منابع انسانی
# HR Domain Knowledge Pack — HR Intelligent Assistant

> **English TL;DR:** This pack encodes the HR Management Decision Engine (Agensi skill `hr-management-engine`, v1.0) as structured domain knowledge for the HR-assistant product. It is *derived and adapted*, not a copy: every module is restructured in Persian, calibrated for the Iranian market (labor law, social insurance, hiring channels, currency), and annotated with how each piece feeds the product's features (F1 RAG Q&A with citations, F2 task-delay signals, F6 role-based dashboards). Host-company profile: founded 2026, 5 staff, seed-funded, platform model → engine stage **startup** (score 1.50, boundary of growth).

---

## ۱. هدف این پک (Purpose)

این پک، «موتور تصمیم‌گیری منابع انسانی» را به دانش ساخت‌یافته تبدیل می‌کند که دستیار منابع انسانی باید آن را **بلعیده (index)** و **با ارجاع به منبع** پاسخ دهد. هر فایل:

- با چند بولت انگلیسی (TL;DR) شروع می‌شود — برای کاربران انگلیسی‌زبان و هم‌چنین بهبود بازیابی چندزبانه.
- بدنه فارسی دارد — زبان اصلی محصول.
- بخش «کالیبراسیون ایران» دارد — جاهایی که داده‌های مبنا (benchmark) موتور چین‌محور است و باید با داده‌های ایرانی جایگزین/بازتأیید شود.
- بخش «کاربرد در دستیار» دارد — نحوه استفاده از آن محتوا در قابلیت‌های محصول.

**منبع و منشأ:** مشتق‌شده از مهارت «HR Management Engine» (سازنده: Joker، Agensi، نسخه ۱٫۰، به‌روزرسانی فصلی). این پک بازنویسی اقتباسی است، نه کپی؛ داده‌های عددی بازار چین فقط به‌عنوان الگوی مرجع برچسب‌گذاری شده‌اند.

## ۲. نتیجه طبقه‌بندی شرکت میزبان (Stage Classification)

طبق روتر §۱٫۱ موتور:

| بُعد | مقدار | امتیاز |
|---|---|---|
| سن شرکت | تأسیس ۲۰۲۶ (<۱ سال) | ۱ |
| تعداد کارکنان | ۵ نفر | ۱ |
| درآمد سالانه | ۱۰۰۰ (هر واحد — در باند پایین) | ۱ |
| مدل کسب‌وکار | پلتفرم | ۳ |
| **جمع** | 0.25 × (۱+۱+۱+۳) | **۱٫۵۰** |

**نتیجه: مرحله初创期 (استارتاپی)** با کشش راهبردی «پلتفرم». تجویز مرحله: سازمان مسطح، تمرکز بر بقا، استخدام نخبگان (A-players)، حقوق پایین‌تر + سهم مالکیت، HR رهبری‌شده توسط بنیان‌گذار با برون‌سپاری نقش‌های غیرضروری، سرمایه‌گذاری HR حدود ۲–۳٪ درآمد. برای جزئیات: [01-lifecycle-strategy.md](01-lifecycle-strategy.md)

## ۳. فهرست فایل‌ها (Index)

| فایل | ماژول موتور | خوراک اصلی کدام قابلیت |
|---|---|---|
| [01-lifecycle-strategy.md](01-lifecycle-strategy.md) | §۱ روتر چرخه عمر | منطق شخصی‌سازی دستیار + پروفایل شرکت |
| [02-recruitment-selection.md](02-recruitment-selection.md) | §۲ استخدام و گزینش | تولید کیت مصاحبه، متریک‌های قیف جذب |
| [03-compensation-benefits.md](03-compensation-benefits.md) | §۳ جبران خدمات و مزایا | مدل داده سطوح/باند حقوق، پاسخ با ارجاع |
| [04-performance-management.md](04-performance-management.md) | §۴ مدیریت عملکرد | سیگنال‌های F2 از ClickUp، داشبورد OKR |
| [05-talent-development.md](05-talent-development.md) | §۵ توسعه و جانشین‌پروری | مدل شایستگی، برنامه IDP |
| [06-compliance-employee-relations.md](06-compliance-employee-relations.md) | §۶ انطباق و منابع انسانی | تقویم انطباق، پاسخ حقوقی با ارجاع + سلب مسئولیت |
| [07-hr-digitalization.md](07-hr-digitalization.md) | §۷ تحول دیجیتال + روندها | نقشه ماژول→قابلیت (نگاشت نهایی محصول) |

## ۴. نحوه مصرف در پایپ‌لاین RAG (F1)

1. این ۸ فایل، **پیکره بذر (seed corpus)** پایگاه دانش محصول‌اند؛ آیین‌نامه‌ها و جزوه‌های واقعی شرکت بعداً اضافه می‌شوند.
2. پیش از امبدینگ: نرمال‌سازی فارسی با **Hazm** (اسکیل `$persian-nlp-hazm`) — یک‌دست‌سازی نیم‌فاصله، ارقام، علائم.
3. چانک‌بندی بر اساس **سرفصل‌ها و جداول** (نه طول ثابت) تا ارجاع به منبع دقیق بماند.
4. ذخیره در **Qdrant** (کالکشن `hr-assistant`) — سرور qdrant از پک نصب، مسیر داده داخل پوشه پروژه.
5. هر پاسخ باید **مسیر فایل + عنوان بخش** را به‌عنوان منبع بیاورد.

## ۵. هشدار نگهداری (Maintenance)

- نرخ‌های قانونی (بیمه، حداقل مزد، عیدی، مرخصی زایمان) هر سال شمسی تغییر می‌کنند — در این پک عمداً **سخت‌کد نشده‌اند**؛ هرجا «تأیید سالانه» آمده، قبل از پاسخ‌گویی به‌روزرسانی کنید.
- موتور مبدأ به‌صورت فصلی به‌روز می‌شود؛ این پک را هم‌زمان بازبینی کنید.
