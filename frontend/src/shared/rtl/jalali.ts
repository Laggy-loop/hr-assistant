/**
 * Jalali (Persian calendar) display helpers. Dates are STORED as ISO (UTC) and
 * only rendered in Jalali (AGENTS.md Persian/RTL rules). Conversion comes from
 * jalaali-js (docs/decisions/ADR-0006-jalali-dates.md).
 *
 * Anything unparsable is returned untouched, so a malformed date never blanks
 * a view - it simply shows the raw value.
 */

import { isValidJalaaliDate, toJalaali } from "jalaali-js";

const FA_DIGITS = ["۰", "۱", "۲", "۳", "۴", "۵", "۶", "۷", "۸", "۹"] as const;

/** Latin digits -> Persian digits (U+06F0-U+06F9). */
export function toFaDigits(value: string | number): string {
  return String(value).replace(/\d/g, (digit) => FA_DIGITS[Number(digit)]);
}

function isGregorianDate(year: number, month: number, day: number): boolean {
  const probe = new Date(Date.UTC(year, month - 1, day));
  return (
    probe.getUTCFullYear() === year &&
    probe.getUTCMonth() === month - 1 &&
    probe.getUTCDate() === day
  );
}

/**
 * "2026-12-20" or "2026-12-20T10:00:00Z" -> "۱۴۰۴/۹/۲۹".
 * Empty input -> "".
 */
export function formatJalaliDate(iso: string | null | undefined): string {
  if (!iso) return "";
  const match = /^(\d{4})-(\d{2})-(\d{2})/.exec(iso);
  if (!match) return iso;
  const [, year, month, day] = match;
  if (!isGregorianDate(Number(year), Number(month), Number(day))) return iso;
  const j = toJalaali(Number(year), Number(month), Number(day));
  if (!isValidJalaaliDate(j.jy, j.jm, j.jd)) return iso;
  return toFaDigits(`${j.jy}/${j.jm}/${j.jd}`);
}

// A Gregorian ISO date inside running text. The year range keeps a Jalali date
// written in an ISO-like shape (1405-07-27) untouched: any date this system
// shows is Jalali 13xx-14xx or Gregorian 16xx-21xx, never both.
const ISO_DATE_IN_TEXT = /(?<![\dT-])((?:1[6-9]\d{2}|2\d{3})-\d{2}-\d{2})(?![\dT-])/g;

/**
 * Server-built Persian text that quotes ISO dates (the alert explanation names
 * its evidence windows): each "2026-10-19" in it is shown in Jalali, everything
 * else byte for byte as it was.
 */
export function formatJalaliDates(text: string | null | undefined): string {
  if (!text) return "";
  return text.replace(ISO_DATE_IN_TEXT, (iso) => formatJalaliDate(iso));
}
