// What the reader read in the submitted reading session, and the finish of a book.
import { computed, signal, type ReadonlySignal, type Signal } from "@preact/signals";

import type { MessageKey } from "../messages";
import type { KnownProgress } from "./book-progress";
import type { RecordedReadingSession } from "./ports";

export interface Line {
  readonly message: MessageKey;
  readonly values: Readonly<Record<string, string>>;
}

/** The book that the reader has just said they finished, until the screen changes to another. */
export interface JustFinished {
  readonly bookId: string;
  /** The book progress as the device knew all of it before the finish, or null. */
  readonly known: KnownProgress | null;
  /** Until the celebration is left, it moves. */
  readonly isNew: boolean;
}

export interface Progress {
  /** The words read in the reading session, or null while none are known. */
  readonly words: ReadonlySignal<Line | null>;
  /** How far the reader is in the book, or null where the pages or the book do not tell. */
  readonly pages: ReadonlySignal<Line | null>;
  /** The book that the reader is asked about, whether they finished it, or null. */
  readonly asked: ReadonlySignal<string | null>;
  /** The question. It names the pages where few of those of the book are read. */
  readonly question: ReadonlySignal<Line>;
  readonly ask: (bookId: string) => void;
  readonly cancel: () => void;
  /** Record the finish and open its celebration (SCREEN-087). */
  readonly confirm: () => void;
  /** Forget the question and the finish: when the screen changes. */
  readonly clear: () => void;
}

export interface ProgressPorts {
  readonly recorded: ReadonlySignal<RecordedReadingSession | null>;
  /** The page count of the book of the reading session, or null. */
  readonly pageCount: ReadonlySignal<number | null>;
  /** The pages read in the book that the screen shows, or null while they are not known. */
  readonly pagesRead: ReadonlySignal<number | null>;
  readonly pageCountOf: (bookId: string) => number | null;
  /** The whole book progress of the book that the screen shows, or null. */
  readonly known: ReadonlySignal<KnownProgress | null>;
  readonly justFinished: Signal<JustFinished | null>;
  readonly finishBook: (bookId: string) => void;
  readonly open: () => void;
}

/** The part of the pages of a book under which its finish is questioned. */
const FAR_SHORT = 0.75;

export function createProgress(ports: ProgressPorts): Progress {
  const asked = signal<string | null>(null);

  return {
    words: computed(() => {
      const words = ports.recorded.value?.wordsRead;
      return words === undefined ? null : { message: "wordsRead", values: { words: String(words) } };
    }),
    pages: computed(() => {
      const page = ports.recorded.value?.lastPage;
      const count = ports.pageCount.value;
      // A page beyond the count is of another printing.
      return page === undefined || count === null || page > count
        ? null
        : { message: "pageProgress", values: { page: String(page), count: String(count) } };
    }),
    asked,
    question: computed(() => {
      const pages = ports.pagesRead.value;
      const count = asked.value === null ? null : ports.pageCountOf(asked.value);
      return pages !== null && count !== null && pages < FAR_SHORT * count
        ? { message: "finishBookQuestionPages", values: { pages: String(pages), count: String(count) } }
        : { message: "finishBookQuestion", values: {} };
    }),
    ask: (bookId) => {
      asked.value = bookId;
    },
    cancel: () => {
      asked.value = null;
    },
    confirm: () => {
      const bookId = asked.peek();
      if (bookId !== null) {
        asked.value = null;
        // Read before the finish, which takes the book progress away.
        ports.justFinished.value = { bookId, known: ports.known.peek(), isNew: true };
        ports.finishBook(bookId);
        ports.open();
      }
    },
    clear: () => {
      asked.value = null;
      ports.justFinished.value = null;
    },
  };
}
