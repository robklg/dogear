// Deleting a book, after a question whether the person means it.
import { computed, signal, type ReadonlySignal } from "@preact/signals";

import type { MessageKey } from "../messages";
import { failureMessage } from "./message-keys";
import type { BookApi } from "./ports";

export interface Failure {
  readonly bookId: string;
  readonly message: MessageKey;
}

export interface BookDeletion {
  /** The book that the person is asked about, whether to delete it, or null. */
  readonly asked: ReadonlySignal<string | null>;
  /** What is lost, as the question says it. A parent deletes for every reader. */
  readonly question: ReadonlySignal<MessageKey>;
  /** The book that stayed and why, or null. */
  readonly failure: ReadonlySignal<Failure | null>;
  readonly ask: (bookId: string) => void;
  readonly cancel: () => void;
  /** Delete the book of the question. It is sent once: a failure leaves it to the person to try again. */
  readonly confirm: () => Promise<void>;
  /** Forget the question and the failure: when the screen changes. */
  readonly clear: () => void;
}

export interface BookDeletionPorts {
  readonly api: Pick<BookApi, "deleteBook">;
  /** The account whose sign-in the core server confirmed, or null. Requests leave under it. */
  readonly accountId: ReadonlySignal<string | null>;
  readonly isParent: ReadonlySignal<boolean>;
  /** Whether the device holds a handed-in reading session of the book that the core server lacks. */
  readonly holdsUnsent: (bookId: string) => boolean;
  readonly onDeleted: (bookId: string) => void;
  readonly onNotSignedIn: () => void;
}

export function createBookDeletion(ports: BookDeletionPorts): BookDeletion {
  const asked = signal<string | null>(null);
  const failure = signal<Failure | null>(null);
  let sending = false;

  function fail(bookId: string, message: MessageKey | null): void {
    failure.value = message === null ? null : { bookId, message };
  }

  function clear(): void {
    asked.value = null;
    failure.value = null;
  }

  async function confirm(): Promise<void> {
    const bookId = asked.peek();
    const account = ports.accountId.peek();
    if (bookId === null || sending) {
      return;
    }
    asked.value = null;
    if (account === null) {
      fail(bookId, "tryAgainLater");
      return;
    }
    // The core server counts what it has: unsent reading would pass its limit and be lost.
    if (ports.holdsUnsent(bookId)) {
      fail(bookId, "deleteBookUnsent");
      return;
    }
    sending = true;
    const answer = await ports.api.deleteBook(bookId);
    sending = false;
    // The answer is of an account that the app no longer shows.
    if (ports.accountId.peek() !== account) {
      return;
    }
    // An unknown book is deleted already: the answer to an earlier request can be lost.
    if (answer.kind === "confirmed" || (answer.kind === "rejected" && answer.code === "book_unknown")) {
      ports.onDeleted(bookId);
    } else if (answer.kind === "notSignedIn") {
      ports.onNotSignedIn();
    } else {
      fail(bookId, failureMessage(answer));
    }
  }

  return {
    asked,
    question: computed(() => (ports.isParent.value ? "deleteBookQuestionParent" : "deleteBookQuestion")),
    failure,
    ask: (bookId) => {
      failure.value = null;
      asked.value = bookId;
    },
    cancel: clear,
    confirm,
    clear,
  };
}
