// How the goals went in a finished book (SCREEN-089). The vocabulary is told of
// from the numbers of the book, the averages from the statistics over time.
import { FEWEST_OF_A_POINT, halvesOf } from "./averages";
import { frontOf, shown } from "./graphs";
import type { ReadingSessionStatistics, Statistic } from "./ports";
import type { Line } from "./progress";
import type { Skill } from "./skills";
import { valueIn, type StatisticKey } from "./statistics";

export interface GoalLine extends Line {
  readonly skill: Skill;
}

export interface AveragesOfBook {
  readonly lines: readonly GoalLine[];
  /** Whether a goal has too few reading sessions that count to tell anything. */
  readonly tooFew: boolean;
}

export interface AveragesOfBookFrom {
  /** The statistics over time, in the order of their starts. */
  readonly sessions: readonly ReadingSessionStatistics[];
  readonly bookId: string;
  readonly goals: readonly string[];
  readonly locale: string;
}

/** The reading sessions of the last reading of the book: from its last start on. None where no start is known. */
function lastReading(
  sessions: readonly ReadingSessionStatistics[],
  bookId: string,
): readonly ReadingSessionStatistics[] {
  const ofBook = sessions.filter((session) => session.bookId === bookId);
  const start = ofBook.map(({ startsBook }) => startsBook).lastIndexOf(true);
  return start === -1 ? [] : ofBook.slice(start);
}

/** The line of one statistic over the reading (STAT-011), or null where too few reading sessions count. */
function lineOfBook(
  { inBook, upInBook, downInBook, key }: { inBook: Line["message"]; upInBook: Line["message"]; downInBook: Line["message"]; key: StatisticKey },
  reading: readonly ReadingSessionStatistics[],
  locale: string,
): Line | null {
  const values = reading.flatMap(({ statistics }) => valueIn(statistics, key) ?? []);
  if (values.length < FEWEST_OF_A_POINT) {
    return null;
  }
  const figure = (value: number): string => shown(key, value, locale)?.value ?? "";
  const { change, first, last } = halvesOf(values);
  if (change === "up" || change === "down") {
    return { message: change === "up" ? upInBook : downInBook, values: { first: figure(first), last: figure(last) } };
  }
  const average = values.reduce((sum, value) => sum + value, 0) / values.length;
  return { message: inBook, values: { value: figure(average) } };
}

export function averagesOfBook({ sessions, bookId, goals, locale }: AveragesOfBookFrom): AveragesOfBook {
  const reading = lastReading(sessions, bookId);
  if (reading.length === 0) {
    return { lines: [], tooFew: false };
  }
  const ofGoals = frontOf(goals).flatMap(({ skill, panels }) => {
    const averaged = panels.flatMap((panel) => (panel.draws === "average" ? [panel] : []));
    const lines = averaged.flatMap((panel) => {
      const line = lineOfBook(panel, reading, locale);
      return line === null ? [] : [{ skill, ...line }];
    });
    return averaged.length === 0 ? [] : [lines];
  });
  return { lines: ofGoals.flat(), tooFew: ofGoals.some((lines) => lines.length === 0) };
}

export interface CountsOfBookFrom {
  /** The numbers of the book, from a whole answer. */
  readonly statistics: readonly Statistic[];
  readonly goals: readonly string[];
}

export function countsOfBook({ statistics, goals }: CountsOfBookFrom): readonly GoalLine[] {
  return frontOf(goals).flatMap(({ skill, panels }) =>
    panels.flatMap((panel) =>
      panel.draws === "count" && (valueIn(statistics, panel.key) ?? 0) === 0
        ? [{ skill, message: panel.noneInBook, values: {} }]
        : [],
    ),
  );
}
