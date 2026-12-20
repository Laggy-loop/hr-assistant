# ADR-0006 — Jalali dates: jalaali-js behind one formatting helper

- **Status:** Accepted (M7, 2026-12-20)
- Decides the BUILD-SPEC §9 "Jalali calendar library: choose and record in an ADR" point.

## Context
AGENTS.md (Persian / RTL rules): dates are stored as ISO UTC and **shown in Jalali**.
Until M7 no product view rendered a date; mounting the alerts view (evidence windows)
and the citation chips (effective dates) exposed raw Gregorian ISO dates.

## Decision
`jalaali-js` (MIT, no dependencies, ESM + TypeScript types; version pinned in
`frontend/package-lock.json`) wrapped by `frontend/src/shared/rtl/jalali.ts`:

- `formatJalaliDate(iso)` → `۱۴۰۵/۹/۲۹` (Jalali, Persian digits) — a date field, or the
  date part of an ISO date-time;
- `formatJalaliDates(text)` → the same conversion for every ISO date *inside*
  server-built Persian text (the alert explanation quotes its evidence windows:
  "بازه‌ی 2026-10-19 تا 2026-11-08" is shown with Jalali dates);
- `toFaDigits(value)` for any other numeric output.

Components never call the library directly and never format dates by hand.

## Why a library and not a hand-written converter
The Jalali calendar is an observational algorithm with leap-year rules that are easy
to get subtly wrong. `jalaali-js` is the reference implementation used across the
Persian web ecosystem. The wrapper keeps it swappable and gives one place for the
display format (unpadded `year/month/day`, Persian digits) and for the fallback:
an unparsable input is shown as-is rather than blanking a view.

## Verification
Checked against known Nowruz dates (2026-03-21 → 1405/1/1, 2024-03-20 → 1403/1/1,
2028-03-20 → 1407/1/1) and the library's documented example (2016-04-11 → 1395/1/23).
The in-text conversion is pinned by the e2e (the rendered alert explanation holds
no ISO date and a `۱۴۰۵/m/d` one); demo windows: 2026-10-19 → 1405/7/27,
2026-11-08 → 1405/8/17.

## Consequences
- One new frontend dependency (documented in the M7 PR description).
- The Test Console (internal tool, English labels allowed) still prints ISO dates.
- The API stays ISO: `window`, `effective_date` and the raw `explanation_fa` are
  machine-readable; only the view converts.
- `formatJalaliDates` matches Gregorian years 1600–2999 only, so a Jalali date that
  a model wrote in an ISO-like shape (`1405-07-27`) is left untouched, and so are
  date-times (not matched) and invalid dates (shown as written).
- The model-written ANSWER text is displayed verbatim and is never rewritten — a
  Gregorian date inside an answer stays as the cited source states it
  (QUESTIONS.md Q20).
- Date-TIMES are not displayed anywhere yet; when a view needs them, extend the
  helper rather than formatting inline, and decide the timezone explicitly.
