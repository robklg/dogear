// The statistics that the app can show, and the ones that each screen shows.
//
// To change what a screen shows, edit its list below. To add a statistic, add
// its key to the table and its names to both message catalogs, and derive it in
// server/derived/src/dogear_derived/statistics.py.
import type { MessageKey } from "../messages";
import { minutesAsFigure, numberAsFigure } from "./format";
import type { Statistic } from "./ports";

/** A statistic as a person reads it: the number and its name. */
export interface ShownStatistic {
  readonly key: string;
  readonly value: string;
  readonly name: MessageKey;
}

interface Entry {
  readonly format: (value: number, locale: string) => string;
  /** The name of one of them, and that of any other number. */
  readonly one: MessageKey;
  readonly many: MessageKey;
}

const table = {
  reading_sessions: { format: numberAsFigure, one: "statisticReadingSession", many: "statisticReadingSessions" },
  reading_minutes: { format: minutesAsFigure, one: "statisticReadingTime", many: "statisticReadingTime" },
  pages: { format: numberAsFigure, one: "statisticPage", many: "statisticPages" },
  stars: { format: numberAsFigure, one: "statisticStar", many: "statisticStars" },
  points: { format: numberAsFigure, one: "statisticPoint", many: "statisticPoints" },
} as const satisfies Readonly<Record<string, Entry>>;

export type StatisticKey = keyof typeof table;

export const statisticKeys = Object.keys(table) as readonly StatisticKey[];

/** What the book screen shows, in this order. A reader has stars or points, by their tier. */
export const bookStatistics: readonly StatisticKey[] = [
  "reading_sessions",
  "reading_minutes",
  "pages",
  "stars",
  "points",
];

/** What the shelf of finished books shows beside each spine, in this order. */
export const finishedBookStatistics: readonly StatisticKey[] = ["reading_minutes", "reading_sessions"];

/** The value of a statistic in an answer, or null where the answer lacks it. */
export function valueIn(answer: readonly Statistic[], key: StatisticKey): number | null {
  return answer.find((statistic) => statistic.key === key)?.value ?? null;
}

/** The statistics of an answer that the keys name, in the order of the keys. One that the answer lacks is left out. */
export function statisticsOf(
  answer: readonly Statistic[],
  keys: readonly StatisticKey[],
  locale: string,
): readonly ShownStatistic[] {
  return keys.flatMap((key) => {
    const value = valueIn(answer, key);
    const { format, one, many } = table[key];
    return value === null ? [] : [{ key, value: format(value, locale), name: value === 1 ? one : many }];
  });
}
