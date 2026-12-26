// What the reader read in the submitted reading session, and the finished book.
import { computed, signal, type ReadonlySignal } from "@preact/signals";

import type { MessageKey } from "../messages";
import type { RecordedReadingSession } from "./ports";

export interface Line {
  readonly message: MessageKey;
  readonly values: Readonly<Record<string, string>>;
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
  /** The book that the reader said they finished, or null. */
  readonly finished: ReadonlySignal<string | null>;
  /** That a book is finished, or null. */
  readonly notice: ReadonlySignal<MessageKey | null>;
  readonly ask: (bookId: string) => void;
  readonly cancel: () => void;
  readonly confirm: () => void;
  /** Forget the question and the answer: when the screen changes. */
  readonly clear: () => void;
}

export interface ProgressPorts {
  readonly recorded: ReadonlySignal<RecordedReadingSession | null>;
  /** The page count of the book of the reading session, or null. */
  readonly pageCount: ReadonlySignal<number | null>;
  /** The pages read in the book that the screen shows, or null while they are not known. */
  readonly pagesRead: ReadonlySignal<number | null>;
  readonly pageCountOf: (bookId: string) => number | null;
  readonly finishBook: (bookId: string) => void;
}

/** The part of the pages of a book under which its finish is questioned. */
const FAR_SHORT = 0.75;

export function createProgress(ports: ProgressPorts): Progress {
  const asked = signal<string | null>(null);
  const finished = signal<string | null>(null);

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
    finished,
    notice: computed(() => (finished.value === null ? null : "bookFinished")),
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
        finished.value = bookId;
        ports.finishBook(bookId);
      }
    },
    clear: () => {
      asked.value = null;
      finished.value = null;
    },
  };
}
