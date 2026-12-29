// The statistics that the app can show, and the ones that each screen shows.
//
// To change what a screen shows, edit its list below. To add a statistic, add
// its key to the table and its names to both message catalogs, and derive it in
// server/derived/src/dogear_derived/statistics.py.
import type { MessageKey } from "../messages";
import { minutesAsFigure, numberAsFigure, percentAsFigure, tenthsAsFigure } from "./format";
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
  average_pages: { format: numberAsFigure, one: "statisticAveragePage", many: "statisticAveragePages" },
  points: { format: numberAsFigure, one: "statisticPoint", many: "statisticPoints" },
  reading_speed: { format: numberAsFigure, one: "statisticReadingSpeed", many: "statisticReadingSpeed" },
  understanding: { format: percentAsFigure, one: "statisticUnderstanding", many: "statisticUnderstanding" },
  right_inferential_answers: {
    format: percentAsFigure,
    one: "statisticInferentialAnswers",
    many: "statisticInferentialAnswers",
  },
  days_read: { format: numberAsFigure, one: "statisticDayRead", many: "statisticDaysRead" },
  words_learned: { format: numberAsFigure, one: "statisticWordLearned", many: "statisticWordsLearned" },
  unknown_words: { format: numberAsFigure, one: "statisticUnknownWord", many: "statisticUnknownWords" },
  unknown_words_rate: {
    format: tenthsAsFigure,
    one: "statisticUnknownWordsRate",
    many: "statisticUnknownWordsRate",
  },
} as const satisfies Readonly<Record<string, Entry>>;

export type StatisticKey = keyof typeof table;

export const statisticKeys = Object.keys(table) as readonly StatisticKey[];

/** What the book screen shows, in this order. The texts call a point a dog-ear. */
export const bookStatistics: readonly StatisticKey[] = ["reading_sessions", "reading_minutes", "pages", "points"];

/** What the shelf of finished books shows beside each spine, in this order. */
export const finishedBookStatistics: readonly StatisticKey[] = ["reading_minutes", "reading_sessions"];

/** What the celebration of a finished book shows of its reading, in this order (SCREEN-088). */
export const celebrationStatistics: readonly StatisticKey[] = [
  "days_read",
  "reading_sessions",
  "average_pages",
  "reading_minutes",
  "points",
  "words_learned",
];

/** What a parent sees of each reading session on a day of a reader, in this order (SCREEN-103). */
export const readerDayStatistics: readonly StatisticKey[] = ["reading_minutes", "understanding", "points"];

/** What a parent sees of each reading session in a book of a reader, in this order (SCREEN-104). */
export const readerBookSessionStatistics: readonly StatisticKey[] = [
  "reading_minutes",
  "pages",
  "understanding",
  "reading_speed",
  "unknown_words",
  "points",
];

/** What a parent sees of one reading session of a reader as a statistic (SCREEN-105). */
export const readerSessionStatistics: readonly StatisticKey[] = ["reading_minutes"];

/** The figures of a book of a reader, each beside the usual one, in this order (SCREEN-104). */
export const bookFigures: readonly StatisticKey[] = ["understanding", "reading_speed", "unknown_words_rate"];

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
