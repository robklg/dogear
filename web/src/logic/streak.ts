// The streak as the app shows it. The core server derives it and tells its last
// day, and the device knows the date where the reader is (STREAK-002).
import { numberAsFigure } from "./format";
import type { Streak } from "./ports";
import type { Line } from "./progress";

function datePart(value: number, digits = 2): string {
  return String(value).padStart(digits, "0");
}

/** The date of a moment in milliseconds by the calendar of the device, as `YYYY-MM-DD`: that of a start. */
export function dayOf(moment: number): string {
  const date = new Date(moment);
  return `${datePart(date.getFullYear(), 4)}-${datePart(date.getMonth() + 1)}-${datePart(date.getDate())}`;
}

// Counted on a calendar without a change of the clock, so each day has one day before it.
function dayBefore(day: string): string {
  const date = new Date(`${day}T00:00:00.000Z`);
  date.setUTCDate(date.getUTCDate() - 1);
  return date.toISOString().slice(0, 10);
}

/** Whether no whole day was missed: the last day is yesterday or later. */
export function stands({ lastDay }: Streak, today: string): boolean {
  return lastDay >= dayBefore(today);
}

export function streakLine({ days }: Streak, locale: string): Line {
  return { message: days === 1 ? "streakOne" : "streakMany", values: { count: numberAsFigure(days, locale) } };
}
