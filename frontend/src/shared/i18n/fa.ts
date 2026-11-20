/**
 * All Persian user-facing strings live ONLY in this file (AGENTS.md rule).
 * Components reference keys; never inline Persian text.
 */

export const fa = {
  app: {
    title: "دستیار هوشمند منابع انسانی",
    subtitle: "پاسخ مستند به پرسش‌های HR و هشدار زودهنگام پشتیبانی از نیروها",
  },
  shell: {
    brand: "دستیار HR",
    footer: "نمونه‌ی اولیه — فقط داده‌ی مصنوعی",
    navChat: "گفت‌وگو",
    navConsole: "کنسول آزمون",
    metaError: "اتصال به سامانه برقرار نشد.",
  },
  chat: {
    heading: "گفت‌وگو با دستیار منابع انسانی",
    placeholder: "پرسش خود را بنویسید…",
    send: "بپرس",
    empty: "پرسشی از آیین‌نامه‌ها بپرسید؛ پاسخ با ارجاع به بند می‌آید.",
    loading: "در حال یافتن پاسخ…",
    error: "خطا در دریافت پاسخ:",
    citationsTitle: "منابع پاسخ",
    unknownNotice: "پاسخی یافت نشد؛ پرسش شما برای کارشناس منابع انسانی ثبت شد.",
  },
  home: {
    heading: "به دستیار منابع انسانی خوش آمدید",
    body: "این پوسته‌ی رابط کاربری است. گفت‌وگوی پرسش‌وپاسخ با ارجاع به منبع فعال است؛ نمای هشدارها پس از M4 اضافه می‌شود.",
    checklistTitle: "نقشه‌ی ساخت",
    checklist: [
      "پوسته‌ی رابط فارسی راست‌به‌چپ",
      "گفت‌وگو با ارجاع به منبع (F1)",
      "نمای هشدارها با توضیح‌پذیری (F2)",
    ],
  },
  console: {
    heading: "Test Console",
    body: "Internal tool for dev/test/demo environments only (PLATFORM-STANDARDS §6.2).",
    screensNote: "Screens arrive with M5; the backend /dev/* routes already exist behind the env guard.",
  },
} as const;

export type FaStrings = typeof fa;
