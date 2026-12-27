// The weeks of the year: the days read and the reading time of each week from
// Monday (STAT-008), in every book language.
import { messages, type MessageKey } from "../messages";
import { minutesAsFigure, numberAsFigure } from "./format";
import type { ReadingSessionStatistics } from "./ports";
import { statisticsOf, valueIn, type ShownStatistic } from "./statistics";
import type { Line } from "./progress";
import { dayInWords, DAYS_IN_A_WEEK, daysBetween, placeOf, WEEKS, yearUpTo } from "./year";

/** The scale of the reading time ends at a multiple of this many minutes. */
const MINUTES_OF_A_STEP = 60;

export interface Bars {
  readonly title: MessageKey;
  /** The height of each week, from 0 to 1 of the scale, the first week first. */
  readonly heights: readonly number[];
  /** The end of the scale, as a figure. */
  readonly top: string;
  /** The name for assistive technology. */
  readonly name: Line;
}

export interface ShownWeeks {
  /** The numbers of this week. */
  readonly now: readonly ShownStatistic[];
  readonly minutes: Bars;
  readonly days: Bars;
}

interface BarsOf {
  readonly title: MessageKey;
  readonly values: readonly number[];
  readonly end: number;
  readonly format: (value: number, locale: string) => string;
  readonly from: string;
  readonly to: string;
  readonly locale: string;
}

function barsOf({ title, values, end, format, from, to, locale }: BarsOf): Bars {
  return {
    title,
    heights: values.map((value) => value / end),
    top: format(end, locale),
    name: {
      message: "barsName",
      values: {
        name: messages.value[title],
        from: dayInWords(from, locale),
        to: dayInWords(to, locale),
        most: format(Math.max(...values), locale),
        now: format(values.at(-1) ?? 0, locale),
      },
    },
  };
}

export function weeksOf(sessions: readonly ReadingSessionStatistics[], today: string, locale: string): ShownWeeks {
  const year = yearUpTo(today);
  const minutes = Array.from({ length: WEEKS }, () => 0);
  const days = Array.from({ length: WEEKS }, () => new Set<string>());
  for (const { day, statistics } of sessions) {
    if (placeOf(day, year) === null) {
      continue;
    }
    const week = Math.floor(daysBetween(year.first, day) / DAYS_IN_A_WEEK);
    days[week]?.add(day);
    minutes[week] = (minutes[week] ?? 0) + (valueIn(statistics, "reading_minutes") ?? 0);
  }
  const daysRead = days.map((found) => found.size);
  const span = { from: year.first, to: today, locale };
  return {
    now: statisticsOf(
      [
        { key: "days_read", value: daysRead.at(-1) ?? 0 },
        { key: "reading_minutes", value: minutes.at(-1) ?? 0 },
      ],
      ["days_read", "reading_minutes"],
      locale,
    ),
    minutes: barsOf({
      title: "weeksReadingTime",
      values: minutes,
      end: Math.max(1, Math.ceil(Math.max(...minutes) / MINUTES_OF_A_STEP)) * MINUTES_OF_A_STEP,
      format: minutesAsFigure,
      ...span,
    }),
    days: barsOf({ title: "weeksDaysRead", values: daysRead, end: DAYS_IN_A_WEEK, format: numberAsFigure, ...span }),
  };
}
