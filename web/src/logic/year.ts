// The year of the statistics over time: the 52 weeks up to and with this one, on
// one axis for every graph. Days are `YYYY-MM-DD`, counted on a calendar in
// UTC, so a change of the clock does no harm.
export const WEEKS = 52;

export const DAYS_IN_A_WEEK = 7;
const DAYS = WEEKS * DAYS_IN_A_WEEK;
const DAY_MILLISECONDS = 86_400_000;
/** A month that starts later than this has no room for its name. */
const LAST_PLACE_OF_A_MONTH = 0.9;
const MONTHS_OF_THE_AXIS = [0, 3, 6, 9];

export interface Year {
  /** The Monday of the first week. */
  readonly first: string;
  /** The Sunday of this week. */
  readonly last: string;
}

function dateOf(day: string): Date {
  return new Date(`${day}T00:00:00.000Z`);
}

function dayAfter(day: string, days: number): string {
  return new Date(dateOf(day).getTime() + days * DAY_MILLISECONDS).toISOString().slice(0, 10);
}

/** How many days the second day is after the first. */
export function daysBetween(first: string, day: string): number {
  return Math.round((dateOf(day).getTime() - dateOf(first).getTime()) / DAY_MILLISECONDS);
}

export function yearUpTo(today: string): Year {
  // Monday is 0.
  const weekday = (dateOf(today).getUTCDay() + 6) % DAYS_IN_A_WEEK;
  const last = dayAfter(today, DAYS_IN_A_WEEK - 1 - weekday);
  return { first: dayAfter(last, 1 - DAYS), last };
}

/** Where a day stands on the axis, from 0 to 1, or null where it is outside the year. */
export function placeOf(day: string, { first }: Year): number | null {
  const after = daysBetween(first, day);
  return after < 0 || after >= DAYS ? null : after / (DAYS - 1);
}

/** The short names of the months of the axis, each at the place of its first day, in the order of the year. */
export function monthsOf(year: Year, locale: string): readonly { readonly place: number; readonly name: string }[] {
  const format = new Intl.DateTimeFormat(locale, { month: "short", timeZone: "UTC" });
  const firstYear = dateOf(year.first).getUTCFullYear();
  return [firstYear, firstYear + 1].flatMap((calendarYear) =>
    MONTHS_OF_THE_AXIS.flatMap((month) => {
      const date = new Date(Date.UTC(calendarYear, month, 1));
      const place = placeOf(date.toISOString().slice(0, 10), year);
      return place === null || place > LAST_PLACE_OF_A_MONTH ? [] : [{ place, name: format.format(date) }];
    }),
  );
}

/** A day in words: "June 1". */
export function dayAndMonth(day: string, locale: string): string {
  return new Intl.DateTimeFormat(locale, { day: "numeric", month: "long", timeZone: "UTC" }).format(dateOf(day));
}

/** A day with its weekday, "Saturday, March 14", with the year where it is not the year of today. */
export function weekdayOfDay(day: string, today: string, locale: string): string {
  const year = day.slice(0, 4) === today.slice(0, 4) ? {} : { year: "numeric" as const };
  return new Intl.DateTimeFormat(locale, {
    weekday: "long",
    day: "numeric",
    month: "long",
    ...year,
    timeZone: "UTC",
  }).format(dateOf(day));
}

/** A day with its year: "June 1, 2025". */
export function dayInWords(day: string, locale: string): string {
  return new Intl.DateTimeFormat(locale, { day: "numeric", month: "long", year: "numeric", timeZone: "UTC" }).format(
    dateOf(day),
  );
}
