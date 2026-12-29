// What a parent sees first of the reading of the chosen reader: today, the streak, this week and the book read last
// (SCREEN-100). It is asked for only while the screen of the reader shows, and the device keeps nothing of it.
import { computed, signal, type ReadonlySignal } from "@preact/signals";

import { locale, type MessageKey } from "../messages";
import { MINUTE, numberAsFigure, readingTimeInWords } from "./format";
import type { Book, Clock, Covers, HouseholdReadingApi, ReadingOverview, Scheduler } from "./ports";
import type { Line } from "./progress";
import { createRead, type ReadState } from "./read";
import type { ShownStatistic } from "./statistics";
import { dayOf, stands } from "./streak";
import { weeksOf } from "./weeks";

export interface ShownBookReadLast {
  readonly title: string;
  readonly author: string | null;
  /** Where the browser finds the cover, or null where the book has none. */
  readonly cover: string | null;
  /** The page of the bookmark or that the book is finished, or null. */
  readonly place: Line | null;
}

export type ShownOverview =
  /** The reader has no reading session: one line in place of the overview. */
  | { readonly kind: "none" }
  | {
      readonly kind: "reading";
      readonly today: Line;
      /** Null while no streak stands. */
      readonly streak: Line | null;
      /** The days read and the reading time of this week. */
      readonly week: readonly ShownStatistic[];
      readonly book: ShownBookReadLast | null;
    };

interface Looking {
  /** The date of the device. */
  readonly today: string;
  readonly locale: string;
  readonly coverOf: (bookId: string) => string;
}

function todayLine({ days }: ReadingOverview, { today, locale: shownIn }: Looking): Line {
  const read = days.find(({ day }) => day === today);
  if (read === undefined) {
    return { message: "readerNotToday", values: {} };
  }
  const time = readingTimeInWords(read.minutes * MINUTE, shownIn);
  return time === null
    ? { message: "readerReadTodayUnderMinute", values: {} }
    : { message: "readerReadToday", values: { time } };
}

function streakOf({ streak }: ReadingOverview, { today, locale: shownIn }: Looking): Line | null {
  if (streak === undefined || !stands(streak, today)) {
    return null;
  }
  return {
    message: streak.days === 1 ? "readerStreakOne" : "readerStreakMany",
    values: { count: numberAsFigure(streak.days, shownIn) },
  };
}

function bookOf({ bookReadLast }: ReadingOverview, { coverOf }: Looking): ShownBookReadLast | null {
  if (bookReadLast === undefined) {
    return null;
  }
  const { book, lastPage, finished } = bookReadLast;
  return {
    title: book.title,
    author: book.author ?? null,
    cover: book.hasCover ? coverOf(book.id) : null,
    place: placeOfBook(book, lastPage, finished),
  };
}

/** The line that tells where a reader is in a book: that it is finished, the page of the bookmark, or null. */
export function placeOfBook(book: Book, lastPage: number | undefined, finished: boolean): Line | null {
  if (finished) {
    return { message: "readerBookFinished", values: {} };
  }
  if (lastPage === undefined) {
    return null;
  }
  return book.pageCount === undefined || lastPage > book.pageCount
    ? { message: "readerBookPage", values: { page: String(lastPage) } }
    : { message: "readerBookPageOf", values: { page: String(lastPage), count: String(book.pageCount) } };
}

/** The overview as it shows on a day. */
export function shownOverview(answer: ReadingOverview, looking: Looking): ShownOverview {
  if (answer.days.length === 0 && answer.bookReadLast === undefined) {
    return { kind: "none" };
  }
  return {
    kind: "reading",
    today: todayLine(answer, looking),
    streak: streakOf(answer, looking),
    week: weeksOf(answer.days, looking.today, looking.locale).now,
    book: bookOf(answer, looking),
  };
}

export interface ReaderReadPorts {
  readonly scheduler: Scheduler;
  /** The account that the device shows, or null. */
  readonly accountId: ReadonlySignal<string | null>;
  /** The chosen reader of the household, or null while none is known. */
  readonly readerId: ReadonlySignal<string | null>;
  /** Whether the screen that shows the read shows. */
  readonly shown: ReadonlySignal<boolean>;
  /** Whether the core server confirmed the sign-in of the account that the device shows. */
  readonly maySend: ReadonlySignal<boolean>;
  /** Whether the core server left the check of the sign-in unanswered. */
  readonly unanswered: ReadonlySignal<boolean>;
  readonly clock: Clock;
  readonly onNotSignedIn: () => void;
}

/** An answer, with the date of the device when it came. */
interface Answered<Data> {
  readonly day: string;
  readonly data: Data;
}

export interface ReaderRead<Data> {
  /** How far the request has come. */
  readonly state: ReadonlySignal<ReadState>;
  /** Ask again, for a request that asks for more than before. */
  readonly refresh: () => Promise<void>;
  /** The answer of today, or null. One of an earlier day would be told as the state of today. */
  readonly value: ReadonlySignal<Data | null>;
  /** The date of the device, read anew with each answer, when the screen shows and on `wake`. */
  readonly today: ReadonlySignal<string>;
  /** That the value is awaited or out of reach. */
  readonly pending: ReadonlySignal<MessageKey>;
  readonly wake: () => Promise<void>;
}

function isOutOfReach({ kind }: ReadState): boolean {
  return kind === "unreachable" || kind === "refused";
}

/**
 * A read about the chosen reader, asked for again each time its screen shows. With a part, such as a book of the
 * reader, it is about that part, and nothing is asked while the part is null.
 */
export function createReaderRead<Data>(
  ports: ReaderReadPorts,
  request: (readerId: string, part: string) => ReturnType<Parameters<typeof createRead<string, Data>>[0]["request"]>,
  part?: ReadonlySignal<string | null>,
): ReaderRead<Data> {
  const { clock, accountId, readerId } = ports;
  const today = signal(dayOf(clock.now()));
  function lookUpDay(): void {
    today.value = dayOf(clock.now());
  }
  // One text of the identifiers: an equal text is the same key, so nothing is asked anew for it.
  const key = computed(() => {
    const identifiers = [accountId.value, readerId.value, part === undefined ? "" : part.value];
    return identifiers.includes(null) ? null : identifiers.join(" ");
  });
  const read = createRead<string, Answered<Data>>({
    scheduler: ports.scheduler,
    key,
    maySend: computed(() => ports.maySend.value && ports.shown.value),
    request: async (asked) => {
      const [, reader = "", own = ""] = asked.split(" ");
      const answer = await request(reader, own);
      lookUpDay();
      return answer.kind === "confirmed" ? { kind: "confirmed", data: { day: today.peek(), data: answer.data } } : answer;
    },
    onNotSignedIn: ports.onNotSignedIn,
  });
  ports.shown.subscribe((shows) => {
    if (shows) {
      lookUpDay();
    }
  });
  return {
    state: read.state,
    refresh: read.refresh,
    value: computed(() => {
      const answered = read.value.value;
      return answered?.day === today.value ? answered.data : null;
    }),
    today,
    pending: computed(() =>
      isOutOfReach(read.state.value) || ports.unanswered.value ? "readerReadingOffline" : "readerReadingAwaited",
    ),
    wake: async () => {
      lookUpDay();
      return read.state.peek().kind === "loaded" ? read.refresh() : read.wake();
    },
  };
}

// The functions are properties, so a component can pass one on as a handler.
export interface ReaderOverview {
  /** Null while there is no answer. */
  readonly shown: ReadonlySignal<ShownOverview | null>;
  /** What to say in its place, or null. */
  readonly notice: ReadonlySignal<MessageKey | null>;
  /** Ask once more: when the network returns or the app comes to the foreground. */
  readonly wake: () => Promise<void>;
}

export interface ReaderOverviewPorts extends ReaderReadPorts {
  readonly api: Pick<HouseholdReadingApi, "getReadingOfReader">;
  readonly covers: Pick<Covers, "ofBook">;
}

export function createReaderOverview(ports: ReaderOverviewPorts): ReaderOverview {
  const read = createReaderRead<ReadingOverview>(ports, async (readerId) => ports.api.getReadingOfReader(readerId));
  const shown = computed(() => {
    const answer = read.value.value;
    return answer === null
      ? null
      : shownOverview(answer, { today: read.today.value, locale: locale.value, coverOf: ports.covers.ofBook });
  });
  return {
    shown,
    notice: computed(() => (shown.value === null ? read.pending.value : null)),
    wake: read.wake,
  };
}
