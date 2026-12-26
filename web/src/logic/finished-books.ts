// The books that the reader finished, each with the statistics of that reading,
// and the other books beside them. The core server derives them; what the
// device finished or handed in counts before the core server has it.
import { computed, type ReadonlySignal } from "@preact/signals";

import { locale } from "../messages";
import { onAnswered } from "./answered-writes";
import type { Books } from "./books";
import type { PendingWrite } from "./device-record";
import type { Book, FinishedBook, FinishedBooksApi, KeyValueStorage, Scheduler } from "./ports";
import { createRead } from "./read";
import type { Reading } from "./reading";
import { finishedBookStatistics, statisticsOf, valueIn, type ShownStatistic } from "./statistics";
import { forgetFinishedBooks, keepFinishedBooks, storedFinishedBooks } from "./stored-finished-books";

export interface ShownFinishedBook {
  readonly book: Book;
  /** Empty without a reading session, and while the core server has not told them. */
  readonly statistics: readonly ShownStatistic[];
}

// The functions are properties, so a component can pass one on as a handler.
export interface FinishedBooks {
  /** The books that are neither current nor finished, in the order in which they were added. */
  readonly others: ReadonlySignal<readonly Book[]>;
  /** The finished books but the current book, the one finished last first. */
  readonly finished: ReadonlySignal<readonly ShownFinishedBook[]>;
  /** Ask the core server again: a change may have changed them. */
  readonly refresh: () => Promise<void>;
  /** Ask once more: when the network returns. */
  readonly wake: () => Promise<void>;
}

export interface FinishedBooksPorts {
  readonly api: FinishedBooksApi;
  readonly storage: KeyValueStorage;
  readonly scheduler: Scheduler;
  readonly reading: Pick<Reading, "accountId" | "pendingWrites">;
  readonly books: Pick<Books, "others">;
  /** When the last reading session of each book that has a bookmark stopped. */
  readonly stops: ReadonlySignal<ReadonlyMap<string, string>>;
  /** Whether the core server confirmed the sign-in of the account whose record the device shows. */
  readonly maySend: ReadonlySignal<boolean>;
  readonly signedOut: ReadonlySignal<boolean>;
  readonly onNotSignedIn: () => void;
}

/** The writes whose answer changes what the core server says of the finished books. */
const CHANGING: readonly PendingWrite["kind"][] = ["finish", "summary", "readingTime", "pagesComplete"];

type Finish = Extract<PendingWrite, { readonly kind: "finish" }>;

function finishesOf(writes: readonly PendingWrite[]): readonly Finish[] {
  return writes.filter((write) => write.kind === "finish");
}

/** The finished books once these finishes are recorded. A new finish has no statistics until the core server tells. */
function withFinishes(
  finishedBooks: readonly FinishedBook[],
  finishes: readonly Finish[],
): readonly FinishedBook[] {
  const ofBook = new Map(finishedBooks.map((finished) => [finished.bookId, finished]));
  for (const { bookId, finishedAt } of finishes) {
    const known = ofBook.get(bookId);
    if (known === undefined || Date.parse(known.finishedAt) < Date.parse(finishedAt)) {
      ofBook.set(bookId, { bookId, finishedAt, statistics: [] });
    }
  }
  return [...ofBook.values()].sort((one, other) => Date.parse(other.finishedAt) - Date.parse(one.finishedAt));
}

export function createFinishedBooks(ports: FinishedBooksPorts): FinishedBooks {
  const { api, storage, reading, books, stops, signedOut } = ports;

  const list = createRead<string, readonly FinishedBook[]>({
    scheduler: ports.scheduler,
    key: reading.accountId,
    maySend: ports.maySend,
    request: async () => api.listFinishedBooks(),
    onNotSignedIn: ports.onNotSignedIn,
    kept: {
      read: (account) => storedFinishedBooks(storage, account),
      write: (account, finishedBooks) => {
        // An answer that comes after the sign-out puts nothing back on the device.
        if (!signedOut.peek()) {
          keepFinishedBooks(storage, account, finishedBooks);
        }
      },
    },
  });

  // Those of the answer and of the device, without the books that the reader handed in since.
  const known = computed(() =>
    withFinishes(list.value.value ?? [], finishesOf(reading.pendingWrites.value)).filter(({ bookId, finishedAt }) => {
      const stoppedAt = stops.value.get(bookId);
      return stoppedAt === undefined || Date.parse(stoppedAt) < Date.parse(finishedAt);
    }),
  );

  async function refresh(): Promise<void> {
    await list.refresh();
  }

  onAnswered(reading, (answered) => {
    if (!answered.some(({ kind }) => CHANGING.includes(kind))) {
      return;
    }
    const finishes = finishesOf(answered);
    if (finishes.length > 0) {
      list.update((finishedBooks) => withFinishes(finishedBooks ?? [], finishes));
    }
    void refresh();
  });

  // A sign-out takes them off the device.
  let owner = reading.accountId.peek();
  reading.accountId.subscribe((accountId) => {
    owner = accountId ?? owner;
  });
  signedOut.subscribe((out) => {
    if (out && owner !== null) {
      forgetFinishedBooks(storage, owner);
    }
  });

  return {
    others: computed(() => {
      const finished = new Set(known.value.map(({ bookId }) => bookId));
      return books.others.value.filter(({ id }) => !finished.has(id));
    }),
    finished: computed(() => {
      const shelved = new Map(books.others.value.map((book) => [book.id, book]));
      return known.value.flatMap(({ bookId, statistics }) => {
        const book = shelved.get(bookId);
        const isRead = (valueIn(statistics, "reading_sessions") ?? 0) > 0;
        return book === undefined
          ? []
          : [{ book, statistics: isRead ? statisticsOf(statistics, finishedBookStatistics, locale.value) : [] }];
      });
    }),
    refresh,
    wake: async () => (list.state.peek().kind === "loaded" ? list.refresh() : list.wake()),
  };
}
