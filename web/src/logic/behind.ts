// When an answer of the core server about a book is whole: the one rule for it.
// The core server lacks something of a book while the device holds a hand-in, a
// photo or complete pages of it without an answer. An answer is whole when
// nothing was lacking as it was asked for, and nothing began to since.
import { computed, signal, type ReadonlySignal } from "@preact/signals";

import type { HeldSession, PendingWrite } from "./device-record";
import type { Reading } from "./reading";

/** Whether an answer that was asked for at the moment of the mark is whole for the book, read as a signal. */
export type IsWhole = (bookId: string) => boolean;

// The functions are properties, so a component can pass one on as a handler.
export interface Behind {
  /** Whether the core server lacks something of the book, or the device does not know yet. Read as a signal. */
  readonly lacks: (bookId: string) => boolean;
  /** As `lacks`, but while the device has not read its photos yet, no photo counts as waiting. */
  readonly holds: (bookId: string) => boolean;
  /** Call it as a request is sent. */
  readonly mark: () => IsWhole;
  /**
   * Call the listener with the book of a handed-in reading session whose pages were told and of which a photo or a
   * removal got its answer. No write follows it.
   */
  readonly onLatePhotos: (listener: (bookId: string) => void) => void;
}

export interface BehindPorts {
  readonly reading: Pick<Reading, "sessions" | "pendingWrites" | "untold">;
  /** The reading sessions with a photo that waits, or null until the device knows. */
  readonly waitingSessions: ReadonlySignal<ReadonlySet<string> | null>;
}

/** The writes of a reading session without which the core server lacks something of its book. */
const LACKED: readonly PendingWrite["kind"][] = ["start", "stop", "timer", "summary", "pagesComplete"];

interface Lack {
  readonly books: ReadonlySet<string>;
  /** A reading session that the device forgot may be of any book. */
  readonly everyBook: boolean;
}

interface Counts {
  readonly ofBook: ReadonlyMap<string, number>;
  readonly ofEveryBook: number;
}

/** Whether the reading session is handed in on the device and not refused for good. */
function isHandedIn({ summary, refusal }: HeldSession): boolean {
  return summary !== null && refusal?.final !== true;
}

export function createBehind({ reading, waitingSessions }: BehindPorts): Behind {
  const lack = computed((): Lack => {
    const ids = new Set([
      ...reading.pendingWrites.value.flatMap((write) =>
        LACKED.includes(write.kind) && "readingSessionId" in write ? [write.readingSessionId] : [],
      ),
      ...(waitingSessions.value ?? []),
      ...reading.untold.value,
    ]);
    const books = new Set<string>();
    let everyBook = false;
    for (const id of ids) {
      const session = reading.sessions.value.find((held) => held.id === id);
      if (session === undefined) {
        everyBook = true;
      } else if (isHandedIn(session) && session.bookId !== null) {
        books.add(session.bookId);
      }
    }
    return { books, everyBook };
  });

  // How often each book began to lack something. It does not rise when that ends.
  const counts = signal<Counts>({ ofBook: new Map(), ofEveryBook: 0 });
  let before: Lack = { books: new Set(), everyBook: false };
  lack.subscribe((now) => {
    const begun = [...now.books].filter((bookId) => !before.books.has(bookId));
    const beginsEvery = now.everyBook && !before.everyBook;
    before = now;
    if (begun.length === 0 && !beginsEvery) {
      return;
    }
    const { ofBook, ofEveryBook } = counts.peek();
    const raised = new Map(ofBook);
    for (const bookId of begun) {
      raised.set(bookId, (raised.get(bookId) ?? 0) + 1);
    }
    counts.value = { ofBook: raised, ofEveryBook: ofEveryBook + (beginsEvery ? 1 : 0) };
  });

  const isIn = (found: Lack, bookId: string): boolean => found.everyBook || found.books.has(bookId);
  const holds = (bookId: string): boolean => isIn(lack.value, bookId);

  return {
    holds,
    lacks: (bookId) => waitingSessions.value === null || holds(bookId),
    mark: () => {
      // Computed from the signals now, so the order in which they tell their readers does not matter.
      const atCall = lack.peek();
      const countsAtCall = counts.peek();
      return (bookId) => {
        const { ofBook, ofEveryBook } = counts.value;
        return (
          !isIn(atCall, bookId) &&
          ofEveryBook === countsAtCall.ofEveryBook &&
          ofBook.get(bookId) === countsAtCall.ofBook.get(bookId)
        );
      };
    },
    onLatePhotos: (listener) => {
      let waitingBefore = waitingSessions.peek();
      waitingSessions.subscribe((waiting) => {
        const gone = [...(waitingBefore ?? [])].filter((id) => waiting?.has(id) !== true);
        waitingBefore = waiting;
        const untold = reading.untold.peek();
        for (const id of gone) {
          const session = reading.sessions.peek().find((held) => held.id === id);
          if (session !== undefined && isHandedIn(session) && session.bookId !== null && !untold.includes(id)) {
            listener(session.bookId);
          }
        }
      });
    },
  };
}
