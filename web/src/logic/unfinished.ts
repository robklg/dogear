// The unfinished reading sessions of the reader: those that the device holds,
// and those that only the core server knows, from another device. Of one that
// both know, the device tells: it has the text and the photos.
import { computed, signal, type ReadonlySignal } from "@preact/signals";

import { locale, type MessageKey } from "../messages";
import type { Books } from "./books";
import { lacksTime, writesOf } from "./device-record";
import { MINUTE, momentInWords, readForOf, startOfText, type ReadFor } from "./format";
import type { Navigation } from "./navigation";
import type {
  ReadingSessionReads,
  Scheduler,
  UnfinishedReadingSession,
  UnfinishedReadingSessionApi,
} from "./ports";
import { createRead } from "./read";
import type { Reading } from "./reading";
import { intervalsOf, timerOf } from "./timer";

export interface UnfinishedSession {
  readonly id: string;
  /** When it started, as a person reads it. */
  readonly startedAt: string;
  /** How long the reader read, or that the time still counts: a message and its values. */
  readonly readFor: ReadFor;
  /** The start of what the reader wrote. Empty when there is nothing. */
  readonly text: string;
  /** Whether only the core server knows it, so this device has no text and no unsent photos of it. */
  readonly isElsewhere: boolean;
  /** Whether its timer stands, so the reader can read on. */
  readonly canReadOn: boolean;
}

interface Counted {
  readonly message: MessageKey;
  readonly values: { readonly count: string };
}

// The functions are properties, so a component can pass one on as a handler.
export interface Unfinished {
  /** Those of the current book, in the order in which they started. */
  readonly sessions: ReadonlySignal<readonly UnfinishedSession[]>;
  /** The one of the current book, or null where it has none or several. */
  readonly only: ReadonlySignal<UnfinishedSession | null>;
  /** The books that have one. */
  readonly bookIds: ReadonlySignal<ReadonlySet<string>>;
  /**
   * What opens the current book: the label of the primary action, and the accessible name of the cover, which has a
   * place for the title and tells an unfinished reading session.
   */
  readonly action: ReadonlySignal<{ readonly label: MessageKey; readonly name: MessageKey }>;
  /** Show the screen of the current book. */
  readonly open: () => void;
  /** How many the current book has. */
  readonly told: ReadonlySignal<Counted>;
  readonly goOn: (id: string) => void;
  /** Go on with one and let its timer run again. */
  readonly readOn: (id: string) => void;
  /** Whether the reader is asked to confirm that a new one replaces them. */
  readonly asked: ReadonlySignal<boolean>;
  readonly ask: () => void;
  readonly cancel: () => void;
  /** What a new one deletes. */
  readonly question: ReadonlySignal<Counted>;
  readonly confirmation: ReadonlySignal<MessageKey>;
  /** Discard those of the current book and start a new one. The reader confirmed it. */
  readonly startAgain: () => void;
  /** Discard those of the current book and start none, as in a book of another account. The reader confirmed it. */
  readonly discard: () => void;
  /** What confirms a discard without a new start. */
  readonly discardConfirmation: ReadonlySignal<MessageKey>;
  /** Ask the core server for its list: a screen that shows it appears. */
  readonly show: () => void;
  /** Ask once more: when the network returns. */
  readonly wake: () => Promise<void>;
}

export interface UnfinishedPorts {
  readonly api: UnfinishedReadingSessionApi;
  /** Asks for one reading session, and has the device take in what the answer tells. */
  readonly reads: ReadingSessionReads;
  readonly scheduler: Scheduler;
  readonly reading: Pick<
    Reading,
    "accountId" | "sessions" | "unfinished" | "discards" | "startInstead" | "discard" | "goOn" | "readOnIn"
  >;
  readonly books: Pick<Books, "current" | "belongsTo">;
  readonly navigation: Pick<Navigation, "open" | "home">;
  /** Whether the core server confirmed the sign-in of the account whose record the device shows. */
  readonly maySend: ReadonlySignal<boolean>;
  readonly onNotSignedIn: () => void;
}

interface Known {
  readonly session: UnfinishedReadingSession;
  readonly draft: string;
  readonly isElsewhere: boolean;
}

function shown({ session, draft, isElsewhere }: Known, language: string): UnfinishedSession {
  const { id, startedAt, stoppedAt, intervals } = session;
  const paused = intervals === undefined ? undefined : Math.floor(timerOf(intervals) / MINUTE);
  return {
    id,
    isElsewhere,
    canReadOn: stoppedAt !== undefined,
    startedAt: momentInWords(startedAt, language),
    readFor:
      stoppedAt === undefined
        ? { message: "unfinishedRunning", values: {} }
        : readForOf(startedAt, stoppedAt, language, paused),
    text: startOfText(draft),
  };
}

export function createUnfinished(ports: UnfinishedPorts): Unfinished {
  const { api, reads, reading, books, navigation } = ports;
  const asked = signal(false);
  const wanted = signal(false);

  /** Ask for each reading session of the device by itself that the core server lists otherwise than the device holds it. */
  function check(listed: readonly UnfinishedReadingSession[]): void {
    for (const held of reading.unfinished.peek()) {
      const other = listed.find(({ id }) => id === held.id);
      // One that only runs lacks nothing: the reader may read on, on another device.
      const differs = other === undefined || lacksTime(held, other);
      // What is still to send gets an answer of its own.
      if (differs && held.confirmed !== "none" && writesOf(held).length === 0) {
        void reads.getReadingSession(held.id);
      }
    }
  }

  const list = createRead<string, readonly UnfinishedReadingSession[]>({
    scheduler: ports.scheduler,
    key: computed(() => (wanted.value ? reading.accountId.value : null)),
    maySend: ports.maySend,
    request: async () => {
      const answer = await api.listUnfinishedReadingSessions();
      if (answer.kind === "confirmed") {
        check(answer.data);
      }
      return answer;
    },
    onNotSignedIn: ports.onNotSignedIn,
  });

  // The device knows more of these than the list of the core server, which may be older.
  const own = computed(() => new Set([...reading.sessions.value.map(({ id }) => id), ...reading.discards.value]));
  let before: ReadonlySet<string> = own.peek();
  own.subscribe((now) => {
    const gone = [...before].filter((id) => !now.has(id));
    before = now;
    // What the device is done with was handed in or discarded. A list from before that still has it.
    if (gone.length > 0) {
      list.update((listed) => (listed ?? []).filter(({ id }) => !gone.includes(id)));
    }
  });

  const known = computed<readonly Known[]>(() => {
    const held = reading.unfinished.value.flatMap(({ id, bookId, startedAt, stoppedAt, pauses, draft }) =>
      bookId === null || startedAt === null
        ? []
        : [
            {
              session: {
                id,
                bookId,
                startedAt,
                ...(stoppedAt === null ? {} : { stoppedAt }),
                ...(pauses === undefined ? {} : { intervals: intervalsOf({ startedAt, stoppedAt, pauses }) }),
              },
              draft,
              isElsewhere: false,
            },
          ],
    );
    const elsewhere = (list.value.value ?? [])
      .filter(({ id }) => !own.value.has(id))
      .map((session) => ({ session, draft: "", isElsewhere: true }));
    return [...held, ...elsewhere].sort(
      (one, other) => Date.parse(one.session.startedAt) - Date.parse(other.session.startedAt),
    );
  });
  const ofCurrent = computed(() => known.value.filter(({ session }) => session.bookId === books.current.value?.id));
  const isOne = computed(() => ofCurrent.value.length === 1);
  const values = computed(() => ({ count: String(ofCurrent.value.length) }));

  const sessions = computed(() => ofCurrent.value.map((session) => shown(session, locale.value)));

  return {
    sessions,
    only: computed(() => (isOne.value ? (sessions.value[0] ?? null) : null)),
    bookIds: computed(() => new Set(known.value.map(({ session }) => session.bookId))),
    action: computed(() => ({
      label: "openAction",
      name: ofCurrent.value.length === 0 ? "openBook" : "openUnfinishedBook",
    })),
    open: () => {
      if (books.current.peek() !== null) {
        navigation.open("book");
      }
    },
    told: computed(() => ({ message: isOne.value ? "unfinishedOne" : "unfinishedMany", values: values.value })),
    goOn: (id) => {
      const chosen = ofCurrent.peek().find(({ session }) => session.id === id);
      if (chosen !== undefined) {
        reading.goOn(chosen.session);
        // Behind the reading session, so that the reader comes back to the books.
        navigation.home();
      }
    },
    readOn: (id) => {
      const chosen = ofCurrent.peek().find(({ session }) => session.id === id);
      if (chosen?.session.stoppedAt !== undefined) {
        reading.readOnIn(chosen.session);
        navigation.home();
      }
    },
    asked,
    ask: () => {
      asked.value = true;
    },
    cancel: () => {
      asked.value = false;
    },
    question: computed(() => ({
      message: isOne.value ? "startAgainQuestion" : "startAgainQuestionMany",
      values: values.value,
    })),
    confirmation: computed(() => (isOne.value ? "startAgainConfirm" : "startAgainConfirmMany")),
    startAgain: () => {
      const book = books.current.peek();
      if (book !== null && asked.peek() && books.belongsTo(book.id) === null) {
        asked.value = false;
        reading.startInstead(
          ofCurrent.peek().map(({ session }) => session.id),
          book.id,
        );
        navigation.home();
      }
    },
    discard: () => {
      if (asked.peek()) {
        asked.value = false;
        // Taken first: each discard takes one off the list.
        for (const { session } of [...ofCurrent.peek()]) {
          reading.discard(session.id);
        }
      }
    },
    discardConfirmation: computed(() => (isOne.value ? "discardConfirm" : "discardConfirmMany")),
    show: () => {
      if (wanted.peek()) {
        void list.refresh();
      } else {
        wanted.value = true;
      }
    },
    wake: async () => (list.state.peek().kind === "loaded" ? list.refresh() : list.wake()),
  };
}
