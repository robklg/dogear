// Where the reader is in each book, and what they read there. The core server
// derives the bookmarks; what the device handed in or finished counts before
// the core server has it.
import { computed, signal, type ReadonlySignal } from "@preact/signals";

import { locale, type MessageKey, type PlainSentence } from "../messages";
import { onAnswered } from "./answered-writes";
import type { Books } from "./books";
import type { HeldSession, PendingWrite } from "./device-record";
import { MINUTE, momentInWords, readForOf, type ReadFor } from "./format";
import { timeShown, type TimeShown } from "./reading-time";
import { timerMilliseconds } from "./timer";
import type { LanguageCode } from "./languages";
import type { Navigation } from "./navigation";
import type { Answer, Bookmark, BookmarkApi, KeyValueStorage, Retelling, Scheduler } from "./ports";
import type { Line } from "./progress";
import { isHandedIn } from "./quiz";
import { scoreOf } from "./score";
import { createRead } from "./read";
import type { Reading } from "./reading";
import { forgetBookmarks, keepBookmarks, keepRetelling, storedBookmarks, storedRetelling } from "./stored-bookmarks";

/** What the screen of a book says of the last reading session in it. */
export interface ShownBookmark {
  /** The page that the reader is at, or else the words that they read, or null where neither is known. */
  readonly page: ReadFor | null;
  /** When that reading session ended, as a person reads it. */
  readonly moment: string;
  readonly readFor: ReadFor;
  /** The reading time that can be changed, or null under a minute. */
  readonly time: TimeShown | null;
  /** What the reader read in it, or null while the app has no text. */
  readonly retelling: string | null;
  /** What to say in place of a retelling that is being written, or null. */
  readonly notice: MessageKey | null;
  /** What that reading session earned, in one sentence, or null where the core server tells nothing. */
  readonly score: Line | null;
  /** Whether a question on it waits for its answer. */
  readonly hasOpenQuestions: boolean;
}

// The functions are properties, so a component can pass one on as a handler.
export interface Bookmarks {
  /** Whether the current book has one. */
  readonly has: ReadonlySignal<boolean>;
  /** That of the current book, or null. */
  readonly shown: ReadonlySignal<ShownBookmark | null>;
  /** The reading session of the bookmark of the current book, once the core server has its hand-in, or null. */
  readonly readingSessionId: ReadonlySignal<string | null>;
  /** On which page the reading session likely started, or null where no bookmark of before it tells. */
  readonly startNote: ReadonlySignal<PlainSentence | null>;
  /** Start to read the current book. */
  readonly start: () => void;
  /** Ask the core server again: a screen that shows the current book appears. */
  readonly show: () => void;
  /** No screen shows the current book, so no retelling is asked for. */
  readonly hide: () => void;
  /** Whether the core server has answered, or left the question unanswered. */
  readonly settled: ReadonlySignal<boolean>;
  /** Ask once more: when the network returns. */
  readonly wake: () => Promise<void>;
  /** When the reading session of each bookmark stopped, by book, with what the device handed in. */
  readonly stops: ReadonlySignal<ReadonlyMap<string, string>>;
}

export interface BookmarkPorts {
  readonly api: BookmarkApi;
  readonly storage: KeyValueStorage;
  readonly scheduler: Scheduler;
  readonly reading: Pick<
    Reading,
    "accountId" | "session" | "sessions" | "pendingWrites" | "statedTimes" | "takenTime" | "start"
  >;
  readonly books: Pick<Books, "current" | "belongsTo">;
  readonly navigation: Pick<Navigation, "home">;
  /** The language of the app, in which a retelling is asked for. */
  readonly language: ReadonlySignal<LanguageCode>;
  /** The reading sessions with a photo that waits, or null until the device knows. */
  readonly waitingSessions: ReadonlySignal<ReadonlySet<string> | null>;
  /** Whether a photo waits for its answer. */
  readonly sending: ReadonlySignal<boolean>;
  /** Whether the core server confirmed the sign-in of the account whose record the device shows. */
  readonly maySend: ReadonlySignal<boolean>;
  readonly signedOut: ReadonlySignal<boolean>;
  readonly onNotSignedIn: () => void;
}

// A model that refuses or breaks its format does so again, and each question costs money.
const RETELLING_ATTEMPTS = 3;

interface Finish {
  readonly bookId: string;
  readonly finishedAt: string;
}

/** A reading session that the device handed in, as the bookmark that it makes. */
function bookmarkOf({ id, bookId, startedAt, stoppedAt, pauses }: HeldSession): readonly Bookmark[] {
  if (bookId === null || startedAt === null || stoppedAt === null) {
    return [];
  }
  const timer =
    pauses === undefined
      ? {}
      : { timerMinutes: Math.floor(timerMilliseconds({ startedAt, stoppedAt, pauses }) / MINUTE) };
  return [{ bookId, readingSessionId: id, startedAt, stoppedAt, ...timer, hasStory: false }];
}

/**
 * The bookmarks once these reading sessions are handed in and these books are
 * finished, as the core server derives them (SES-009).
 */
function withChanges(
  bookmarks: readonly Bookmark[],
  handedIn: readonly Bookmark[],
  finishes: readonly Finish[],
): readonly Bookmark[] {
  const ofBook = new Map(bookmarks.map((bookmark) => [bookmark.bookId, bookmark]));
  for (const bookmark of handedIn) {
    const other = ofBook.get(bookmark.bookId);
    if (other === undefined || Date.parse(other.stoppedAt) < Date.parse(bookmark.stoppedAt)) {
      ofBook.set(bookmark.bookId, bookmark);
    }
  }
  for (const { bookId, finishedAt } of finishes) {
    const bookmark = ofBook.get(bookId);
    if (bookmark !== undefined && Date.parse(bookmark.stoppedAt) < Date.parse(finishedAt)) {
      ofBook.delete(bookId);
    }
  }
  return [...ofBook.values()];
}

function handedInBy(writes: readonly PendingWrite[], sessions: readonly HeldSession[]): readonly Bookmark[] {
  const ids = new Set(writes.flatMap((write) => (write.kind === "summary" ? [write.readingSessionId] : [])));
  return sessions.filter(({ id }) => ids.has(id)).flatMap(bookmarkOf);
}

function finishedBy(writes: readonly PendingWrite[]): readonly Finish[] {
  return writes.filter((write) => write.kind === "finish");
}

/** Whether an answered write changed what the core server says of a bookmark. */
function changesQuestions({ kind }: PendingWrite): boolean {
  return kind === "answer" || kind === "pagesComplete" || kind === "readingTime";
}

/** The page where the count of the book allows it, else the words. A page beyond the count is of another printing. */
function pageOf({ lastPage, wordsRead }: Bookmark, pageCount: number | undefined): ReadFor | null {
  if (lastPage === undefined) {
    return wordsRead === undefined ? null : { message: "wordsRead", values: { words: String(wordsRead) } };
  }
  return pageCount === undefined || lastPage > pageCount
    ? { message: "bookPage", values: { page: String(lastPage) } }
    : { message: "pageProgress", values: { page: String(lastPage), count: String(pageCount) } };
}

export function createBookmarks(ports: BookmarkPorts): Bookmarks {
  const { api, storage, reading, books, navigation, signedOut } = ports;
  // Whether a screen shows the current book, so its retelling is worth asking for.
  const wanted = signal(false);
  // How often each retelling failed since the app was opened.
  const failures = new Map<string, number>();

  const list = createRead<string, readonly Bookmark[]>({
    scheduler: ports.scheduler,
    key: reading.accountId,
    maySend: ports.maySend,
    request: async () => api.listBookmarks(),
    onNotSignedIn: ports.onNotSignedIn,
    kept: {
      read: (account) => storedBookmarks(storage, account),
      write: (account, bookmarks) => {
        // An answer that comes after the sign-out puts nothing back on the device.
        if (!signedOut.peek()) {
          keepBookmarks(storage, account, bookmarks);
        }
      },
    },
  });

  const known = computed(() => {
    const writes = reading.pendingWrites.value;
    return withChanges(list.value.value ?? [], handedInBy(writes, reading.sessions.value), finishedBy(writes));
  });
  const current = computed(() => known.value.find(({ bookId }) => bookId === books.current.value?.id) ?? null);

  // The account, the reading session and the language of the retelling to ask for, or null.
  const retellingKey = computed(() => {
    const account = reading.accountId.value;
    const bookmark = current.value;
    const waiting = ports.waitingSessions.value;
    // A retelling tells what the questions ask, so it waits for them.
    const isAsked = bookmark?.openQuestions === true;
    if (!wanted.value || account === null || bookmark?.hasStory !== true || isAsked || waiting === null) {
      return null;
    }
    const id = bookmark.readingSessionId;
    // What the core server has not got yet, it cannot tell.
    const isUnsent =
      waiting.has(id) ||
      reading.pendingWrites.value.some(
        // A stated time changes nothing of what is told.
        (write) => write.kind !== "finish" && write.kind !== "readingTime" && write.readingSessionId === id,
      );
    return isUnsent ? null : `${account} ${id} ${ports.language.value}`;
  });

  function partsOf(key: string): { account: string; id: string } {
    const [account = "", id = ""] = key.split(" ");
    return { account, id };
  }

  /** Ask for a retelling, and give it up once the core server has failed to write it several times. */
  async function ask(key: string): Promise<Answer<Retelling>> {
    if ((failures.get(key) ?? 0) >= RETELLING_ATTEMPTS) {
      return { kind: "rejected", code: "retelling_unavailable" };
    }
    const answer = await api.tellAgain(partsOf(key).id, ports.language.peek());
    if (answer.kind === "failed") {
      failures.set(key, (failures.get(key) ?? 0) + 1);
    }
    return answer;
  }

  const retelling = createRead<string, Retelling>({
    scheduler: ports.scheduler,
    key: retellingKey,
    maySend: ports.maySend,
    request: ask,
    onNotSignedIn: ports.onNotSignedIn,
    isFinal: ({ text }) => text !== undefined,
    kept: {
      read: (key) => {
        const { account, id } = partsOf(key);
        const text = storedRetelling(storage, account, id, ports.language.peek());
        return text === null ? null : { language: ports.language.peek(), text };
      },
      write: (key, { text }) => {
        const { account, id } = partsOf(key);
        if (text !== undefined && !signedOut.peek()) {
          const bookmarked = new Set(known.peek().map(({ readingSessionId }) => readingSessionId));
          keepRetelling(storage, account, id, ports.language.peek(), text, bookmarked);
        }
      },
    },
  });

  // The device forgets a write that the core server answered, and in time the reading session
  // with it. What the write changed is kept, and the core server is asked what it knows more.
  onAnswered(reading, (answered) => {
    const sessions = reading.sessions.peek();
    const confirmed = sessions.filter((session) => session.confirmed === "summary");
    const handedIn = handedInBy(answered, confirmed);
    const finishes = finishedBy(answered);
    if (handedIn.length > 0 || finishes.length > 0) {
      list.update((bookmarks) => withChanges(bookmarks ?? [], handedIn, finishes));
      void list.refresh();
    } else if (answered.some(changesQuestions)) {
      void list.refresh();
    }
  });

  reading.takenTime.subscribe((taken) => {
    const bookmarks = list.value.peek();
    if (taken !== null && bookmarks !== null) {
      const readingTime = { minutes: taken.minutes, asked: false };
      list.update(() =>
        bookmarks.map((bookmark) =>
          bookmark.readingSessionId === taken.readingSessionId ? { ...bookmark, readingTime } : bookmark,
        ),
      );
    }
  });

  // A photo that is answered late changes the page and the story of a reading session.
  let wasSending = ports.sending.peek();
  ports.sending.subscribe((sending) => {
    if (wasSending && !sending) {
      void list.refresh();
    }
    wasSending = sending;
  });

  // A sign-out takes them off the device.
  let owner = reading.accountId.peek();
  reading.accountId.subscribe((accountId) => {
    owner = accountId ?? owner;
  });
  signedOut.subscribe((out) => {
    if (out && owner !== null) {
      forgetBookmarks(storage, owner);
    }
  });

  const startNote = computed<PlainSentence | null>(() => {
    const session = reading.session.value;
    if (session.kind !== "reading" && session.kind !== "paused" && session.kind !== "awaitingSummary") {
      return null;
    }
    const bookmark = known.value.find(({ bookId }) => bookId === session.bookId);
    // A bookmark that stopped later, of a reading session that was handed in since, says nothing of this start.
    return bookmark?.lastPage === undefined || Date.parse(bookmark.stoppedAt) > Date.parse(session.startedAt)
      ? null
      : { message: "scanStart", values: { page: String(bookmark.lastPage) } };
  });

  return {
    startNote,
    stops: computed(() => new Map(known.value.map(({ bookId, stoppedAt }) => [bookId, stoppedAt]))),
    has: computed(() => current.value !== null),
    shown: computed(() => {
      const bookmark = current.value;
      if (bookmark === null) {
        return null;
      }
      const { readingSessionId: id, startedAt, stoppedAt, readingTime, timerMinutes } = bookmark;
      const times = reading.statedTimes.value;
      const timed = { id, startedAt, stoppedAt, ...(timerMinutes === undefined ? {} : { timerMinutes }) };
      const time = timeShown(timed, readingTime, times, locale.value);
      const text = retelling.value.value?.text ?? null;
      const state = retelling.state.value.kind;
      const isAwaited = text === null && (state === "loading" || state === "loaded");
      return {
        page: pageOf(bookmark, books.current.value?.pageCount),
        moment: momentInWords(bookmark.stoppedAt, locale.value),
        readFor: readForOf(startedAt, stoppedAt, locale.value, time?.minutes ?? timerMinutes),
        time,
        retelling: text,
        notice: isAwaited ? "retellingAwaited" : null,
        score: scoreOf(bookmark.earned, locale.value)?.line ?? null,
        hasOpenQuestions: bookmark.openQuestions === true,
      };
    }),
    readingSessionId: computed(() => {
      const id = current.value?.readingSessionId;
      return id !== undefined && isHandedIn(id, reading.pendingWrites.value) ? id : null;
    }),
    start: () => {
      const book = books.current.peek();
      if (book !== null && books.belongsTo(book.id) === null) {
        reading.start(book.id);
        // Behind the reading session, so that the reader comes back to the books.
        navigation.home();
      }
    },
    show: () => {
      wanted.value = true;
      // A request that is under way or waits for a retry brings the answer by itself.
      if (list.state.peek().kind === "loaded") {
        void list.refresh();
      }
    },
    hide: () => {
      wanted.value = false;
    },
    settled: computed(() => list.state.value.kind !== "idle" && list.state.value.kind !== "loading"),
    wake: async () => {
      await Promise.all([list.state.peek().kind === "loaded" ? list.refresh() : list.wake(), retelling.wake()]);
    },
  };
}
