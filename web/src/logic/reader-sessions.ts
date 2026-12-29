// The reading sessions of the chosen reader by day, as a parent sees them: those of the last weeks on the screen of the
// reader (SCREEN-103), and those of one book on its screen (SCREEN-104). They are asked for only while their screen
// shows, and the device keeps nothing of them.
import { computed, signal, type ReadonlySignal } from "@preact/signals";

import { locale, type MessageKey } from "../messages";
import { clockTime } from "./format";
import type { Answer, HouseholdReadingApi, ReadingSessionOfReader } from "./ports";
import { createReaderRead, type ReaderRead, type ReaderReadPorts } from "./reader-overview";
import {
  readerBookSessionStatistics,
  readerDayStatistics,
  statisticsOf,
  type ShownStatistic,
  type StatisticKey,
} from "./statistics";
import { dayOf } from "./streak";
import { weekdayOfDay } from "./year";

/** How many days before today the first day to show is, without a press. */
const DAYS_BEFORE = 13;

export interface ShownSession {
  readonly id: string;
  /** The title of the book, or null where the screen is of that book. */
  readonly title: string | null;
  /** The time of its start. */
  readonly start: string;
  readonly unfinished: boolean;
  readonly statistics: readonly ShownStatistic[];
}

export interface ShownDay {
  /** As `YYYY-MM-DD`. */
  readonly day: string;
  /** The day in words. */
  readonly name: string;
  /** The reading sessions of the day, the newest first. */
  readonly sessions: readonly ShownSession[];
}

export type ShownDays =
  /** There is no reading session at all. */
  | { readonly kind: "none" }
  | { readonly kind: "days"; readonly days: readonly ShownDay[] };

/** Whether there are earlier days to show, or one is on its way. */
export type Earlier = "none" | "offered" | "awaited";

// The functions are properties, so a component can pass one on as a handler.
export interface ReaderSessions {
  /** Null while there is no answer. */
  readonly shown: ReadonlySignal<ShownDays | null>;
  readonly earlier: ReadonlySignal<Earlier>;
  readonly showEarlier: () => void;
  /** What to say of the request, or null. */
  readonly notice: ReadonlySignal<MessageKey | null>;
  readonly wake: () => Promise<void>;
}

interface Held {
  /** Each once, in the order of the answers. */
  readonly sessions: readonly ReadingSessionOfReader[];
  readonly pages: number;
  readonly more: boolean;
}

interface Day {
  readonly day: string;
  readonly sessions: readonly ReadingSessionOfReader[];
}

export interface SessionsPorts extends ReaderReadPorts {
  readonly api: Pick<HouseholdReadingApi, "listReadingSessionsOfReader">;
}

// Every page that is shown is asked for again, because a new reading session moves the others on.
async function pagesUntil(
  api: SessionsPorts["api"],
  enough: (held: Held) => boolean,
  readerId: string,
  bookId?: string,
): Promise<Answer<Held>> {
  const sessions = new Map<string, ReadingSessionOfReader>();
  for (let page = 1; ; page += 1) {
    const answer = await api.listReadingSessionsOfReader(readerId, page, bookId);
    if (answer.kind !== "confirmed") {
      return answer;
    }
    for (const session of answer.data.readingSessions) {
      sessions.set(session.id, session);
    }
    const held = { sessions: [...sessions.values()], pages: page, more: answer.data.more };
    if (!held.more || enough(held)) {
      return { kind: "confirmed", data: held };
    }
  }
}

/**
 * The days that are known whole, the newest first. While more reading sessions exist, the day of the last one may be
 * cut by the end of its page.
 */
function wholeDays({ sessions, more }: Held): readonly Day[] {
  const days = new Map<string, ReadingSessionOfReader[]>();
  for (const session of sessions) {
    days.set(session.day, [...(days.get(session.day) ?? []), session]);
  }
  const cut = more ? sessions.at(-1)?.day : undefined;
  return [...days]
    .filter(([day]) => day !== cut)
    .sort(([one], [other]) => other.localeCompare(one))
    .map(([day, own]) => ({ day, sessions: own }));
}

function shownDays(
  days: readonly Day[],
  keys: readonly StatisticKey[],
  { today, titled }: { readonly today: string; readonly titled: boolean },
): ShownDays {
  const shownIn = locale.value;
  return {
    kind: "days",
    days: days.map(({ day, sessions }) => ({
      day,
      name: weekdayOfDay(day, today, shownIn),
      sessions: sessions.map(({ id, book, startedAt, handedIn, statistics }) => ({
        id,
        title: titled ? book.title : null,
        start: clockTime(startedAt, shownIn),
        unfinished: !handedIn,
        statistics: statisticsOf(statistics, keys, shownIn),
      })),
    })),
  };
}

function heldOf(sessions: readonly ReadingSessionOfReader[]): Held {
  return { sessions, pages: 1, more: false };
}

/** The days of a reader as they show from the first day on, with these reading sessions, the newest first. */
export function shownReaderDays(
  sessions: readonly ReadingSessionOfReader[],
  { today, first = daysBefore(today, DAYS_BEFORE) }: { readonly today: string; readonly first?: string },
): ShownDays {
  if (sessions.length === 0) {
    return { kind: "none" };
  }
  const days = wholeDays(heldOf(sessions)).filter(({ day }) => day >= first);
  return shownDays(days, readerDayStatistics, { today, titled: true });
}

/** The reading sessions of one book as they show. */
export function shownBookSessions(sessions: readonly ReadingSessionOfReader[], today: string): ShownDays {
  return sessions.length === 0
    ? { kind: "none" }
    : shownDays(wholeDays(heldOf(sessions)), readerBookSessionStatistics, { today, titled: false });
}

interface Shape {
  readonly read: ReaderRead<Held>;
  readonly shown: ReadonlySignal<ShownDays | null>;
  readonly earlier: ReadonlySignal<Earlier>;
  readonly showEarlier: () => void;
  /** The notice of the other read on the same screen. While it has one, an outage is told once. */
  readonly otherNotice: ReadonlySignal<MessageKey | null>;
}

function readerSessions({ read, shown, earlier, showEarlier, otherNotice }: Shape): ReaderSessions {
  return {
    shown,
    earlier,
    showEarlier,
    notice: computed(() => {
      if (otherNotice.value !== null) {
        return null;
      }
      if (shown.value === null) {
        return read.pending.value;
      }
      // What a press asked for is not there, and the core server did not answer.
      const failed = earlier.value === "awaited" && read.state.value.kind === "unreachable";
      return failed ? "readerReadingOffline" : null;
    }),
    wake: read.wake,
  };
}

function daysBefore(day: string, days: number): string {
  const date = new Date(`${day}T00:00:00.000Z`);
  date.setUTCDate(date.getUTCDate() - days);
  return date.toISOString().slice(0, 10);
}

export interface ReaderDaysPorts extends SessionsPorts {
  /** What the overview says in its place, or null. */
  readonly overviewNotice: ReadonlySignal<MessageKey | null>;
}

/** The days of the last two weeks, and earlier ones on a press. */
export function createReaderDays(ports: ReaderDaysPorts): ReaderSessions {
  // The first day that a press set, or null for two weeks.
  const pressed = signal<string | null>(null);
  ports.readerId.subscribe(() => {
    pressed.value = null;
  });
  const firstFrom = (today: string): string => pressed.value ?? daysBefore(today, DAYS_BEFORE);
  // A reading session before the first day shows that every day from that one on is whole.
  const reaches = (held: Held, first: string): boolean => held.sessions.some(({ day }) => day < first);
  const read = createReaderRead<Held>(ports, async (readerId) => {
    const unpressed = daysBefore(dayOf(ports.clock.now()), DAYS_BEFORE);
    // Read for each page: a press during the request moves the first day.
    return pagesUntil(ports.api, (held) => reaches(held, pressed.peek() ?? unpressed), readerId);
  });

  const shown = computed((): ShownDays | null => {
    const held = read.value.value;
    if (held === null) {
      return null;
    }
    const today = read.today.value;
    const first = firstFrom(today);
    if (held.sessions.length === 0) {
      return { kind: "none" };
    }
    const days = wholeDays(held).filter(({ day }) => day >= first);
    return shownDays(days, readerDayStatistics, { today, titled: true });
  });
  const earlier = computed((): Earlier => {
    const held = read.value.value;
    if (held === null) {
      return "none";
    }
    const first = firstFrom(read.today.value);
    if (held.more && !reaches(held, first)) {
      return "awaited";
    }
    return reaches(held, first) ? "offered" : "none";
  });
  return readerSessions({
    read,
    shown,
    earlier,
    otherNotice: ports.overviewNotice,
    showEarlier: () => {
      const held = read.value.peek();
      const first = firstFrom(read.today.peek());
      // The newest day that does not show, also one that the end of a page cuts.
      const hidden = held?.sessions.map(({ day }) => day).filter((day) => day < first) ?? [];
      const newest = hidden.sort().at(-1);
      if (newest === undefined) {
        return;
      }
      pressed.value = daysBefore(newest, DAYS_BEFORE);
      if (earlier.peek() === "awaited") {
        void read.refresh();
      }
    },
  });
}

export interface ReaderBookSessionsPorts extends SessionsPorts {
  /** The chosen book of the chosen reader, or null. */
  readonly bookId: ReadonlySignal<string | null>;
  /** What the books say in their place, or null. */
  readonly booksNotice: ReadonlySignal<MessageKey | null>;
}

/** The reading sessions of one book by day, a page of the core server more on each press. */
export function createReaderBookSessions(ports: ReaderBookSessionsPorts): ReaderSessions {
  const pages = signal(1);
  ports.readerId.subscribe(() => {
    pages.value = 1;
  });
  ports.bookId.subscribe(() => {
    pages.value = 1;
  });
  const read = createReaderRead<Held>(
    ports,
    async (readerId, bookId) =>
      pagesUntil(ports.api, (held) => held.pages >= pages.peek() && wholeDays(held).length > 0, readerId, bookId),
    ports.bookId,
  );

  const shown = computed((): ShownDays | null => {
    const held = read.value.value;
    if (held === null) {
      return null;
    }
    return held.sessions.length === 0
      ? { kind: "none" }
      : shownDays(wholeDays(held), readerBookSessionStatistics, { today: read.today.value, titled: false });
  });
  const earlier = computed((): Earlier => {
    const held = read.value.value;
    if (held?.more !== true) {
      return "none";
    }
    return held.pages < pages.value ? "awaited" : "offered";
  });
  return readerSessions({
    read,
    shown,
    earlier,
    otherNotice: ports.booksNotice,
    showEarlier: () => {
      pages.value += 1;
      void read.refresh();
    },
  });
}
