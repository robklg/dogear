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

interface Panel {
  readonly key: StatisticKey;
  /** What the line shows, in its name for assistive technology. */
  readonly title: MessageKey;
  readonly name: MessageKey;
  readonly up: MessageKey;
  readonly down: MessageKey;
  /** The end of the scale for the highest average of the line. */
  readonly endOf: (highest: number) => number;
}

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
        key: "right_inferential_answers",
        title: "graphInferentialTitle",
        name: "statisticInferentialAnswers",
        up: "changeInferentialUp",
        down: "changeDown",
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
        key: "reading_speed",
        title: "graphSpeedTitle",
        name: "statisticReadingSpeed",
        up: "changeSpeedUp",
        down: "changeSpeedDown",
        endOf: multipleOfFifty,
      },
      {
        key: "understanding",
        title: "statisticUnderstanding",
        name: "statisticUnderstanding",
        up: "changeUnderstandingUp",
        down: "changeDown",
        endOf: hundred,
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
}

interface LineOf {
  readonly panel: Panel;
  /** The reading sessions of one book language, in the order of their starts, those before the year included. */
  readonly sessions: readonly ReadingSessionStatistics[];
  readonly year: Year;
  readonly count: number;
  readonly locale: string;
}

function changeLine(panel: Panel, change: Change, counted: number, locale: string): Line {
  if (typeof change === "object") {
    return {
      message: "changeTooFew",
      values: { needed: numberAsFigure(change.needed, locale), count: numberAsFigure(counted, locale) },
    };
  }
  const message = change === "up" ? panel.up : change === "down" ? panel.down : "changeNone";
  return { message, values: {} };
}

function shown(key: StatisticKey, value: number, locale: string): ShownStatistic | null {
  return statisticsOf([{ key, value: Math.round(value) }], [key], locale)[0] ?? null;
}

export function lineOf({ panel, sessions, year, count, locale }: LineOf): ShownLine {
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
            name: {
              message: "lineName",
              values: {
                name: messages.value[panel.title],
                from: dayInWords(first[0], locale),
                to: dayInWords(last[0], locale),
                first: figure(first[1].average),
                last: figure(last[1].average),
              },
            },
          },
  };
}
