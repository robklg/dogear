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

const MINUTE = 60 * SECOND;
const HOUR = 60 * MINUTE;

function unitOf(unit: "hour" | "minute", count: number, locale: string): string {
  return new Intl.NumberFormat(locale, { style: "unit", unit, unitDisplay: "long" }).format(count);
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
