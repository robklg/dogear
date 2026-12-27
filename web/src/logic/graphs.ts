// The graphs of the skills, and what each panel shows. A new graph is one new
// entry of the list: its skill, its texts and the statistic of each panel.
import { messages, type MessageKey } from "../messages";
import { changeOf, FEWEST_OF_A_POINT, movingAverages, type Change } from "./averages";
import { numberAsFigure } from "./format";
import type { ReadingSessionStatistics } from "./ports";
import type { Line } from "./progress";
import { skills, type Skill } from "./skills";
import { statisticsOf, valueIn, type ShownStatistic, type StatisticKey } from "./statistics";
import { dayInWords, placeOf, type Year } from "./year";

/** A number at a mark needs this much of the width after the number before it. */
const ROOM_FOR_A_NUMBER = 0.07;
/** Further right a number would be cut off. */
const LAST_PLACE_OF_A_NUMBER = 0.98;

interface Shows {
  readonly key: StatisticKey;
  /** What the line shows, in its name for assistive technology. */
  readonly title: MessageKey;
  readonly name: MessageKey;
}

/** A line of moving averages of a statistic. */
interface AveragePanel extends Shows {
  readonly draws: "average";
  readonly up: MessageKey;
  readonly down: MessageKey;
  /** Of one book (STAT-011): the average over it, and a rise and a fall from its first half to its second. */
  readonly inBook: MessageKey;
  readonly upInBook: MessageKey;
  readonly downInBook: MessageKey;
  /** The end of the scale for the highest average of the line. */
  readonly endOf: (highest: number) => number;
}

/** A line of a statistic that counts up and never down (STAT-010). */
interface CountPanel extends Shows {
  readonly draws: "count";
  /** Of a finished book whose numbers lack the statistic: what to know. */
  readonly noneInBook: MessageKey;
}

type Panel = AveragePanel | CountPanel;

export interface Graph {
  readonly skill: Skill;
  readonly title: MessageKey;
  readonly hint: MessageKey;
  /** The goal that the hint names, where it names one. */
  readonly goalInHint?: Skill;
  readonly panels: readonly Panel[];
}

const multipleOfFifty = (highest: number): number => Math.max(1, Math.ceil(highest / 50)) * 50;
const hundred = (): number => 100;

export const graphs: readonly Graph[] = [
  {
    skill: "comprehension",
    title: "graphInferentialTitle",
    hint: "graphInferentialHint",
    goalInHint: "comprehension",
    panels: [
      {
        draws: "average",
        key: "right_inferential_answers",
        title: "graphInferentialTitle",
        name: "statisticInferentialAnswers",
        up: "changeInferentialUp",
        down: "changeDown",
        inBook: "bookInferential",
        upInBook: "bookInferentialUp",
        downInBook: "bookInferentialDown",
        endOf: hundred,
      },
    ],
  },
  {
    skill: "reading_speed",
    title: "graphSpeedTitle",
    hint: "graphSpeedHint",
    panels: [
      {
        draws: "average",
        key: "reading_speed",
        title: "graphSpeedTitle",
        name: "statisticReadingSpeed",
        up: "changeSpeedUp",
        down: "changeSpeedDown",
        inBook: "bookSpeed",
        upInBook: "bookSpeedUp",
        downInBook: "bookSpeedDown",
        endOf: multipleOfFifty,
      },
      {
        draws: "average",
        key: "understanding",
        title: "statisticUnderstanding",
        name: "statisticUnderstanding",
        up: "changeUnderstandingUp",
        down: "changeDown",
        inBook: "bookUnderstanding",
        upInBook: "bookUnderstandingUp",
        downInBook: "bookUnderstandingDown",
        endOf: hundred,
      },
    ],
  },
  {
    skill: "vocabulary",
    title: "graphWordsTitle",
    hint: "graphWordsHint",
    panels: [
      {
        draws: "count",
        key: "words_learned",
        title: "graphWordsTitle",
        name: "statisticWordsLearned",
        noneInBook: "celebrationWords",
      },
    ],
  },
];

/** The graphs, in the order of the list of skills. */
function inOrderOfSkills(): readonly Graph[] {
  return skills.flatMap(({ value }) => graphs.filter(({ skill }) => skill === value));
}

/** The graphs of the skills that are goals (SCREEN-064). */
export function frontOf(goals: readonly string[]): readonly Graph[] {
  return inOrderOfSkills().filter(({ skill }) => goals.includes(skill));
}

export function othersOf(goals: readonly string[]): readonly Graph[] {
  return inOrderOfSkills().filter(({ skill }) => !goals.includes(skill));
}

/** Whether a goal has a graph of averages. */
export function hasAverages(goals: readonly string[]): boolean {
  return frontOf(goals).some(({ panels }) => panels.some(({ draws }) => draws === "average"));
}

export interface Mark {
  /** From 0 to 1 of the width. */
  readonly place: number;
  readonly day: string;
  readonly bookId: string;
  readonly number: number;
  readonly showsNumber: boolean;
}

/** The starts of books within the year, in the order of their days. */
export function marksOf(sessions: readonly ReadingSessionStatistics[], year: Year): readonly Mark[] {
  const starts = sessions
    .flatMap(({ startsBook, day, bookId }) => {
      const place = startsBook ? placeOf(day, year) : null;
      return place === null ? [] : [{ place, day, bookId }];
    })
    .sort((one, other) => one.place - other.place);
  let shownAt = -1;
  return starts.map((start, nth) => {
    const showsNumber = start.place - shownAt >= ROOM_FOR_A_NUMBER && start.place <= LAST_PLACE_OF_A_NUMBER;
    if (showsNumber) {
      shownAt = start.place;
    }
    return { ...start, number: nth + 1, showsNumber };
  });
}

/** A point in parts of the width and of the height, from the top. */
export interface Point {
  readonly x: number;
  readonly y: number;
}

export interface ShownLine {
  readonly key: string;
  readonly name: MessageKey;
  /** The newest average, or null while there is no line. */
  readonly newest: ShownStatistic | null;
  readonly change: Line;
  /** Null while too few reading sessions count. */
  readonly plot: {
    readonly points: readonly Point[];
    /** The end of the scale, as a figure. */
    readonly top: string;
    /** The name for assistive technology. */
    readonly name: Line;
  } | null;
  /** Of a count: how much it grew within the year. */
  readonly grown?: number;
}

interface LineOf {
  readonly panel: Panel;
  /** The reading sessions of one book language, in the order of their starts, those before the year included. */
  readonly sessions: readonly ReadingSessionStatistics[];
  readonly year: Year;
  readonly count: number;
  readonly locale: string;
  /** The day to which a count runs on. Left out, the day of the last reading session. */
  readonly today?: string;
}

function changeLine(panel: AveragePanel,change: Change, counted: number, locale: string): Line {
  if (typeof change === "object") {
    return {
      message: "changeTooFew",
      values: { needed: numberAsFigure(change.needed, locale), count: numberAsFigure(counted, locale) },
    };
  }
  const message = change === "up" ? panel.up : change === "down" ? panel.down : "changeNone";
  return { message, values: {} };
}

/** An average as a person reads it. */
export function shown(key: StatisticKey, value: number, locale: string): ShownStatistic | null {
  return statisticsOf([{ key, value: Math.round(value) }], [key], locale)[0] ?? null;
}

const multipleOfTen = (highest: number): number => Math.max(1, Math.ceil(highest / 10)) * 10;

/** The name of a line for assistive technology: what it shows, its days and its values at both ends. */
function nameOfLine(
  { title }: Shows,
  { from, to, first, last }: { readonly from: string; readonly to: string; readonly first: string; readonly last: string },
  locale: string,
): Line {
  return {
    message: "lineName",
    values: {
      name: messages.value[title],
      from: dayInWords(from, locale),
      to: dayInWords(to, locale),
      first,
      last,
    },
  };
}

/** A sentence of how much the count grew within the year, or that it has not begun. */
function grownLine(total: number, grown: number, locale: string): Line {
  if (total === 0) {
    return { message: "graphWordsNone", values: {} };
  }
  return { message: grown === 1 ? "graphWordsYearOne" : "graphWordsYear", values: { count: numberAsFigure(grown, locale) } };
}

interface CountLineOf extends Pick<LineOf, "sessions" | "year" | "locale" | "today"> {
  readonly panel: CountPanel;
}

/**
 * The count after the last reading session of each day, from the count before the year to today, on a scale from
 * zero. Without a count from before the year the line starts at zero on the day of the first reading session.
 */
export function countLineOf({ panel, sessions, year, locale, today }: CountLineOf): ShownLine {
  // A reading session without the statistic has counted nothing yet.
  const totalOf = ({ statistics }: ReadingSessionStatistics): number => valueIn(statistics, panel.key) ?? 0;
  const [oldest] = sessions;
  const before = sessions.filter(({ day }) => day < year.first).map(totalOf).at(-1) ?? 0;
  const inYear = sessions.filter(({ day }) => placeOf(day, year) !== null);
  const ofDay = new Map<string, number>();
  if (oldest !== undefined) {
    // What was learned before the year, and a first reading session before it, stand at the start of the axis.
    ofDay.set(before > 0 || oldest.day < year.first ? year.first : oldest.day, before);
  }
  for (const session of inYear) {
    ofDay.set(session.day, totalOf(session));
  }
  const newestOfYear = inYear.at(-1);
  const total = newestOfYear === undefined ? before : totalOf(newestOfYear);
  const until = today ?? sessions.at(-1)?.day ?? year.last;
  if (placeOf(until, year) !== null && !ofDay.has(until)) {
    ofDay.set(until, total);
  }
  const days = [...ofDay.entries()].sort(([one], [other]) => one.localeCompare(other));
  const end = multipleOfTen(total);
  const figure = (value: number): string => numberAsFigure(value, locale);
  const first = days[0];
  const last = days.at(-1);
  return {
    key: panel.key,
    name: panel.name,
    newest: shown(panel.key, total, locale),
    change: grownLine(total, total - before, locale),
    grown: total - before,
    plot:
      first === undefined || last === undefined
        ? null
        : {
            points: days.map(([day, value]) => ({ x: placeOf(day, year) ?? 0, y: 1 - value / end })),
            top: figure(end),
            name: nameOfLine(panel, { from: first[0], to: last[0], first: figure(first[1]), last: figure(last[1]) }, locale),
          },
  };
}

export function lineOf({ panel, sessions, year, count, locale, today }: LineOf): ShownLine {
  if (panel.draws === "count") {
    return countLineOf({ panel, sessions, year, locale, ...(today === undefined ? {} : { today }) });
  }
  const counting = sessions.flatMap(({ day, statistics }) => {
    const value = valueIn(statistics, panel.key);
    return value === null ? [] : [{ day, value, place: placeOf(day, year) }];
  });
  const inYear = counting.filter(({ place }) => place !== null);
  const base = { key: panel.key, name: panel.name };
  if (inYear.length < FEWEST_OF_A_POINT) {
    const values = {
      needed: numberAsFigure(FEWEST_OF_A_POINT, locale),
      count: numberAsFigure(inYear.length, locale),
    };
    return { ...base, newest: null, change: { message: "graphTooFew", values }, plot: null };
  }
  const averages = movingAverages(
    counting.map(({ value }) => value),
    count,
  );
  // The last average of each day.
  const ofDay = new Map<string, { readonly x: number; readonly average: number }>();
  counting.forEach(({ day, place }, nth) => {
    const average = averages[nth] ?? null;
    if (place !== null && average !== null) {
      ofDay.set(day, { x: place, average });
    }
  });
  const days = [...ofDay.entries()].sort(([, one], [, other]) => one.x - other.x);
  const end = panel.endOf(Math.max(...days.map(([, { average }]) => average)));
  const figure = (average: number): string => shown(panel.key, average, locale)?.value ?? "";
  const first = days[0];
  const last = days.at(-1);
  return {
    ...base,
    newest: last === undefined ? null : shown(panel.key, last[1].average, locale),
    change: changeLine(
      panel,
      changeOf(
        inYear.map(({ value }) => value),
        count,
      ),
      inYear.length,
      locale,
    ),
    plot:
      first === undefined || last === undefined
        ? null
        : {
            points: days.map(([, { x, average }]) => ({ x, y: 1 - average / end })),
            top: figure(end),
            name: nameOfLine(
              panel,
              { from: first[0], to: last[0], first: figure(first[1].average), last: figure(last[1].average) },
              locale,
            ),
          },
  };
}
