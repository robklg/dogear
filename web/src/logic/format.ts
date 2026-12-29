import type { MessageKey } from "../messages";

const SECOND = 1_000;

function twoDigits(value: number): string {
  return String(value).padStart(2, "0");
}

/** Reading time as minutes and seconds, with the hours in front once there are any: 20:05, 1:02:05. */
export function formatElapsed(milliseconds: number): string {
  const seconds = Math.floor(milliseconds / SECOND);
  const minutes = Math.floor(seconds / 60);
  const hours = Math.floor(minutes / 60);
  const tail = twoDigits(seconds % 60);
  return hours === 0
    ? `${String(minutes)}:${tail}`
    : `${String(hours)}:${twoDigits(minutes % 60)}:${tail}`;
}

export const MINUTE = 60 * SECOND;
const HOUR = 60 * MINUTE;

function unitOf(unit: "hour" | "minute", count: number, locale: string, unitDisplay: "long" | "short" = "long"): string {
  return new Intl.NumberFormat(locale, { style: "unit", unit, unitDisplay }).format(count);
}

/** Minutes of reading as a figure: "1 hr 5 min", "0 min". */
export function minutesAsFigure(minutes: number, locale: string): string {
  const hours = Math.floor(minutes / 60);
  const rest = minutes % 60;
  const parts = [
    ...(hours > 0 ? [unitOf("hour", hours, locale, "short")] : []),
    ...(rest > 0 || hours === 0 ? [unitOf("minute", rest, locale, "short")] : []),
  ];
  return new Intl.ListFormat(locale, { style: "narrow", type: "unit" }).format(parts);
}

export function numberAsFigure(count: number, locale: string): string {
  return new Intl.NumberFormat(locale).format(count);
}

/** A share from 0 to 100 as a figure: "83%". */
export function percentAsFigure(share: number, locale: string): string {
  return new Intl.NumberFormat(locale, { style: "percent" }).format(share / 100);
}

/**
 * Reading time in words, rounded down to whole minutes: "23 minutes",
 * "1 hour and 5 minutes". Null under one minute.
 */
export function readingTimeInWords(milliseconds: number, locale: string): string | null {
  const minutes = Math.floor(milliseconds / MINUTE);
  if (minutes === 0) {
    return null;
  }
  const hours = Math.floor(milliseconds / HOUR);
  const parts = [
    ...(hours > 0 ? [unitOf("hour", hours, locale)] : []),
    ...(minutes % 60 > 0 ? [unitOf("minute", minutes % 60, locale)] : []),
  ];
  return new Intl.ListFormat(locale, { style: "long", type: "conjunction" }).format(parts);
}

/** A message and its values. */
export interface ReadFor {
  readonly message: MessageKey;
  readonly values: Readonly<Record<string, string>>;
}

/** How long a reader read: the minutes that count where they are known, else the time between two moments. */
export function readForOf(startedAt: string, stoppedAt: string, locale: string, minutes?: number): ReadFor {
  const read = minutes === undefined ? Date.parse(stoppedAt) - Date.parse(startedAt) : minutes * MINUTE;
  const time = readingTimeInWords(read, locale);
  return time === null ? { message: "readForUnderMinute", values: {} } : { message: "readFor", values: { time } };
}

/** A moment by the calendar and the clock of the device: "Saturday, March 14 at 4:00 PM". */
export function momentInWords(moment: string, locale: string): string {
  return new Intl.DateTimeFormat(locale, {
    weekday: "long",
    day: "numeric",
    month: "long",
    hour: "numeric",
    minute: "2-digit",
  }).format(Date.parse(moment));
}

/** The time of a moment by the clock of the device: "4:00 PM". */
export function clockTime(moment: string, locale: string): string {
  return new Intl.DateTimeFormat(locale, { hour: "numeric", minute: "2-digit" }).format(Date.parse(moment));
}

/** A number of tenths with at most one decimal: 25 is "2.5". */
export function tenthsAsFigure(tenths: number, locale: string): string {
  return new Intl.NumberFormat(locale, { maximumFractionDigits: 1 }).format(tenths / 10);
}

const TEXT_START = 120;

/** The first characters of a text, with an ellipsis where it goes on. */
export function startOfText(text: string): string {
  const characters = Array.from(text.trim());
  return characters.length <= TEXT_START ? characters.join("") : `${characters.slice(0, TEXT_START).join("").trimEnd()}…`;
}
