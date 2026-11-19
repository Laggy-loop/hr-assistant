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
  },
  home: {
    heading: "به دستیار منابع انسانی خوش آمدید",
    body: "این پوسته‌ی رابط کاربری نسخه‌ی M0 است. گفت‌وگوی پرسش‌وپاسخ با ارجاع به منبع و نمای هشدارها در مایلستون‌های بعدی اضافه می‌شود.",
    checklistTitle: "نقشه‌ی ساخت",
    checklist: [
      "پوسته‌ی رابط فارسی راست‌به‌چپ",
      "گفت‌وگو با ارجاع به منبع (F1)",
      "نمای هشدارها با توضیح‌پذیری (F2)",
    ],
  },
} as const;

export type FaStrings = typeof fa;
