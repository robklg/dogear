// The statistics over time of the signed-in account. The core server answers a
// value for each reading session, asked for only while the screen shows, and the
// app averages them. The device keeps nothing of them.
import { computed, signal, type ReadonlySignal } from "@preact/signals";

import { fill, locale, messages, type Locale, type MessageKey } from "../messages";
import { onAnswered } from "./answered-writes";
import { averageChoices, DEFAULT_AVERAGE } from "./averages";
import type { Behind, IsWhole } from "./behind";
import type { PendingWrite } from "./device-record";
import { numberAsFigure } from "./format";
import { valueIn } from "./statistics";
import { frontOf, lineOf, marksOf, othersOf, type Graph, type Mark, type ShownLine } from "./graphs";
import { languageName, type LanguageCode } from "./languages";
import type { Clock, DayRead, KeyValueStorage, ReadingSessionStatistics, Scheduler, StatisticsApi } from "./ports";
import type { Line } from "./progress";
import { createRead } from "./read";
import type { Reading } from "./reading";
import { skills } from "./skills";
import { keepAverage, storedAverage } from "./stored-average";
import { dayOf } from "./streak";
import { weeksOf, type ShownWeeks } from "./weeks";
import { dayAndMonth, monthsOf, placeOf, yearUpTo } from "./year";

export interface ShownGraph {
  readonly skill: string;
  readonly title: MessageKey;
  /** What to know of the graph, or null. */
  readonly hint: Line | null;
  /** Whether its lines are moving averages. */
  readonly isAverage: boolean;
  readonly lines: readonly ShownLine[];
  readonly marks: readonly Mark[];
}

export interface ShownOverTime {
  /** The graphs of the goals, which stand before the weeks. */
  readonly front: readonly ShownGraph[];
  readonly weeks: ShownWeeks;
  readonly others: readonly ShownGraph[];
  /** The months of the time axis, by their place from 0 to 1. */
  readonly months: readonly { readonly place: number; readonly name: string }[];
  /** The books that start in a drawn graph, each with the number of its mark. */
  readonly books: readonly (Line & { readonly number: number })[];
  /** The book languages of the year, where there are two or more. */
  readonly languages: readonly { readonly code: LanguageCode; readonly name: string; readonly chosen: boolean }[];
  readonly averageOver: number;
  readonly averageChoices: readonly { readonly value: string; readonly label: string }[];
  /** What a point of a line is. */
  readonly average: Line;
}

export interface OverTime {
  /** In the order of their starts. */
  readonly sessions: readonly ReadingSessionStatistics[];
  /** The days read, those of unfinished reading sessions included. */
  readonly days: readonly DayRead[];
  readonly goals: readonly string[];
  /** The chosen book language, or null for that of the last reading session. */
  readonly language: LanguageCode | null;
  readonly count: number;
  readonly today: string;
  readonly locale: Locale;
  readonly titleOf: (bookId: string) => string | null;
}

/** What the statistics screen shows, or null where the year has no handed-in reading session and no day read. */
export function shownOverTime(over: OverTime): ShownOverTime | null {
  const { sessions, days, goals, count, today, titleOf } = over;
  const year = yearUpTo(today);
  const ofYear = sessions.filter(({ day }) => placeOf(day, year) !== null);
  const last = ofYear.at(-1);
  if (last === undefined) {
    // Only unfinished reading sessions: the weeks show, and there is nothing to draw a graph of.
    return days.every(({ day }) => placeOf(day, year) === null)
      ? null
      : {
          front: [],
          weeks: weeksOf(days, today, over.locale),
          others: [],
          months: monthsOf(year, over.locale),
          books: [],
          languages: [],
          averageOver: count,
          averageChoices: [],
          average: { message: "graphAverage", values: { count: numberAsFigure(count, over.locale) } },
        };
  }
  const languages = [...new Set(ofYear.map(({ language }) => language))];
  const chosen = over.language !== null && languages.includes(over.language) ? over.language : last.language;
  const ofLanguage = sessions.filter(({ language }) => language === chosen);
  const marks = marksOf(ofLanguage, year);
  const text = messages.value;

  function shownGraph({ skill, title, hint, goalInHint, panels }: Graph): ShownGraph {
    const goal = skills.find(({ value }) => value === goalInHint);
    const lines = panels.map((panel) =>
      lineOf({ panel, sessions: ofLanguage, year, count, today, locale: over.locale }),
    );
    // How a count begins is said only while it has not grown.
    const hasGrown = lines.some(({ grown }) => grown !== undefined && grown > 0);
    return {
      skill,
      title,
      hint: hasGrown ? null : { message: hint, values: goal === undefined ? {} : { goal: text[goal.label] } },
      isAverage: panels.every(({ draws }) => draws === "average"),
      lines,
      marks,
    };
  }

  // A count of a skill that is no goal shows once it has begun.
  const hasBegun = ({ panels }: Graph): boolean =>
    panels.every(
      ({ draws, key }) =>
        draws === "average" || ofLanguage.some(({ statistics }) => (valueIn(statistics, key) ?? 0) > 0),
    );
  const front = frontOf(goals).map(shownGraph);
  const others = othersOf(goals).filter(hasBegun).map(shownGraph);
  const isDrawn = [...front, ...others].some(({ lines }) => lines.some(({ plot }) => plot !== null));
  return {
    front,
    weeks: weeksOf(days, today, over.locale),
    others,
    months: monthsOf(year, over.locale),
    books: (isDrawn ? marks : []).map(({ number, bookId, day }) => ({
      number,
      message: "graphBook",
      values: { title: titleOf(bookId) ?? text.graphBookOther, day: dayAndMonth(day, over.locale) },
    })),
    languages:
      languages.length < 2
        ? []
        : languages.map((code) => ({ code, name: languageName(code, over.locale), chosen: code === chosen })),
    averageOver: count,
    averageChoices: averageChoices.map((choice) => ({
      value: String(choice),
      label: fill(text.averageChoice, { count: numberAsFigure(choice, over.locale) }),
    })),
    average: { message: "graphAverage", values: { count: numberAsFigure(count, over.locale) } },
  };
}

// The functions are properties, so a component can pass one on as a handler.
export interface StatisticsOverTime {
  /**
   * The reading sessions of the answer, or null while there is none, it is not whole for the book, or the core server
   * lacks something of the book. Read as a signal.
   */
  readonly sessionsFor: (bookId: string) => readonly ReadingSessionStatistics[] | null;
  /** Null while no reading session of the year is known. */
  readonly shown: ReadonlySignal<ShownOverTime | null>;
  /** What to say in its place, or null. */
  readonly notice: ReadonlySignal<MessageKey | null>;
  readonly chooseLanguage: (language: LanguageCode) => void;
  readonly chooseAverage: (count: string) => void;
  /** Ask once more: when the network returns. */
  readonly wake: () => Promise<void>;
}

export interface StatisticsOverTimePorts {
  readonly api: StatisticsApi;
  readonly storage: KeyValueStorage;
  readonly scheduler: Scheduler;
  readonly reading: Pick<Reading, "accountId" | "pendingWrites">;
  readonly clock: Clock;
  readonly behind: Pick<Behind, "lacks" | "mark" | "onLatePhotos">;
  /** Whether a screen shows something of them. */
  readonly shown: ReadonlySignal<boolean>;
  /** The title of a book of the list that the device holds, or null. */
  readonly titleOf: (bookId: string) => string | null;
  readonly goals: ReadonlySignal<readonly string[]>;
  /** Whether the core server confirmed the sign-in of the account whose record the device shows. */
  readonly maySend: ReadonlySignal<boolean>;
  /** Whether the core server left the check of the sign-in unanswered. */
  readonly unanswered: ReadonlySignal<boolean>;
  readonly onNotSignedIn: () => void;
}

/** An answer of the core server, and whether it is whole for a book. */
interface Answered {
  readonly sessions: readonly ReadingSessionStatistics[];
  readonly days: readonly DayRead[];
  readonly isWhole: IsWhole;
}

/** The writes whose answer changes the statistics of a reading session or the days read. */
const CHANGING: readonly PendingWrite["kind"][] = [
  "summary",
  "answer",
  "readingTime",
  "pagesComplete",
  "finish",
  "stop",
  "timer",
  "discard",
];

export function createStatisticsOverTime(ports: StatisticsOverTimePorts): StatisticsOverTime {
  const { api, storage, reading, clock } = ports;
  // The date of the device. No timer watches it: it is read anew at each moment at which the app looks again.
  const today = signal(dayOf(clock.now()));
  function lookUpDay(): void {
    today.value = dayOf(clock.now());
  }

  const read = createRead<string, Answered>({
    scheduler: ports.scheduler,
    key: reading.accountId,
    maySend: computed(() => ports.maySend.value && ports.shown.value),
    request: async () => {
      const isWhole = ports.behind.mark();
      // One read of both, so the graphs and the weeks are of the same moment.
      const [answer, daysRead] = await Promise.all([api.getStatistics(), api.listDaysRead()]);
      lookUpDay();
      if (answer.kind !== "confirmed") {
        return answer;
      }
      return daysRead.kind === "confirmed"
        ? { kind: "confirmed", data: { sessions: answer.data, days: daysRead.data, isWhole } }
        : daysRead;
    },
    onNotSignedIn: ports.onNotSignedIn,
  });
  ports.behind.onLatePhotos(() => void read.refresh());

  onAnswered(reading, (answered) => {
    if (answered.some(({ kind }) => CHANGING.includes(kind))) {
      lookUpDay();
      void read.refresh();
    }
  });
  ports.shown.subscribe((shown) => {
    if (shown) {
      lookUpDay();
    }
  });

  // The choice of a language is of this page, and the number of the average is of the device.
  const language = signal<LanguageCode | null>(null);
  const count = signal(DEFAULT_AVERAGE);
  reading.accountId.subscribe((accountId) => {
    language.value = null;
    count.value = accountId === null ? DEFAULT_AVERAGE : storedAverage(storage, accountId);
  });

  const shown = computed(() => {
    const answered = read.value.value;
    return answered === null
      ? null
      : shownOverTime({
          sessions: answered.sessions,
          days: answered.days,
          goals: ports.goals.value,
          language: language.value,
          count: count.value,
          today: today.value,
          locale: locale.value,
          titleOf: ports.titleOf,
        });
  });

  return {
    sessionsFor: (bookId) => {
      const held = read.value.value;
      return held !== null && held.isWhole(bookId) && !ports.behind.lacks(bookId) ? held.sessions : null;
    },
    shown,
    notice: computed(() => {
      if (shown.value !== null) {
        return null;
      }
      if (read.value.value !== null) {
        return "statisticsEmpty";
      }
      const { kind } = read.state.value;
      return kind === "unreachable" || kind === "refused" || ports.unanswered.value
        ? "statisticsOffline"
        : "statisticsAwaited";
    }),
    chooseLanguage: (chosen) => {
      language.value = chosen;
    },
    chooseAverage: (choice) => {
      const chosen = Number(choice);
      const accountId = reading.accountId.peek();
      if (accountId !== null && averageChoices.includes(chosen)) {
        count.value = chosen;
        keepAverage(storage, accountId, chosen);
      }
    },
    wake: async () => {
      lookUpDay();
      return read.state.peek().kind === "loaded" ? read.refresh() : read.wake();
    },
  };
}
