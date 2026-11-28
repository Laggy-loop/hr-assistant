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
    navConsole: "کنسول مدیریت",
    navAlerts: "هشدارها",
    navData: "دسته‌داده‌های من",
    logout: "خروج",
    roleLabel: "نقش",
    loginRequired: "برای این بخش وارد شوید.",
    metaError: "اتصال به سامانه برقرار نشد.",
    llmStatusOk: "مدل زبانی متصل است",
    llmStatusDegraded: "وضعیت مدل زبانی نامشخص است",
    llmStatusDown: "مدل زبانی در دسترس نیست",
    llmStatusTitle: "وضعیت مدل زبانی",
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
  login: {
    username: "نام کاربری",
    password: "گذرواژه",
    submit: "ورود",
    demoAccountsTitle: "حساب‌های آزمایشی (پس‌ورد همه: تست)",
    demoAccountsList: "کاربر / تست · مدیر / تست · منابع انسانی / تست · مدیرعامل / تست",
    subtitle: "ورود نمایشی — نقش خود را انتخاب کنید (کاربران دمو از قبل ساخته شده‌اند)",
    error: "خطا در ورود",
    note: "ورود واقعی با SSO در پایلوت اضافه می‌شود.",
  },
  notice: {
    ackButton: "می‌فهمم و می‌پذیرم",
  },
  alerts: {
    heading: "هشدارهای حمایتی",
    empty: "هشداری برای نمایش وجود ندارد.",
    tier: "سطح",
    pendingHr: "در انتظار تأیید منابع انسانی",
    suggested: "پاسخ پیشنهادی",
    evidenceTitle: "شواهد (نسبت به خط مبنای خود فرد)",
    confidence: "اطمینان",
    useful: "مفید",
    notRelevant: "بی‌مورد",
    approve: "تأیید و نمایش به مدیر",
    expand: "جزئیات و شواهد",
    collapse: "بستن جزئیات",
  },
  golden: {
    addToSet: "افزودن به مجموعه‌ی طلایی",
    added: "به مجموعه‌ی طلایی اضافه شد.",
  },
  dataCategories: {
    heading: "دسته‌داده‌های من",
  },
  kb: {
    tab: "پایگاه دانش",
    heading: "پایگاه دانش — آپلود سند",
    fileLabel: "فایل (.pdf یا .docx)",
    categoryLabel: "دسته",
    categoryCompany: "آیین‌نامه‌های شرکت",
    categoryLabor: "قوانین وزارت کار",
    previewBtn: "استخراج متن (پیش‌نمایش)",
    confirmBtn: "تأیید و ثبت در پایگاه دانش",
    cancelBtn: "انصراف",
    previewTitle: "متن استخراج‌شده — بازبینی کنید، سپس ثبت کنید",
    managerNote: "آپلود پایگاه دانش فقط برای منابع انسانی و مدیرعامل است.",
    uploaded: "ثبت شد.",
    docsTitle: "اسناد موجود",
  },
  shellExtra: {
    navAlerts: "هشدارها",
    navData: "دسته‌داده‌های من",
    logout: "خروج",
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
