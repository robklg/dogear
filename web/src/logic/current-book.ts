import { computed, signal, type ReadonlySignal } from "@preact/signals";

import type { Book, KeyValueStorage } from "./ports";
import { isRecord, isString } from "./shape";
import { readStored, writeStored } from "./stored";

/** Where the browser's storage holds the current book of an account. */
export function currentBookKey(accountId: string): string {
  return `dogear.currentBook.${accountId}`;
}

export interface CurrentBook {
  /**
   * The book that the books screen offers to start: the one that the reader
   * last chose, added or started on this device, else the book added last.
   * Null while the list holds no book.
   */
  readonly current: ReadonlySignal<Book | null>;
  /** The books of the list but the current book, in the order in which they were added. */
  readonly others: ReadonlySignal<readonly Book[]>;
  /** Make a book of the list the current book, and keep the choice on the device. */
  readonly choose: (bookId: string) => void;
}

export interface CurrentBookPorts {
  readonly storage: KeyValueStorage;
  /** The account whose list the app shows, or null. */
  readonly accountId: ReadonlySignal<string | null>;
  /** The books of the household, in the order in which they were added. */
  readonly list: ReadonlySignal<readonly Book[]>;
}

function bookIdOf(data: unknown): string | null {
  const bookId = isRecord(data) ? data["bookId"] : undefined;
  return isString(bookId) ? bookId : null;
}

export function createCurrentBook({ storage, accountId, list }: CurrentBookPorts): CurrentBook {
  // The id that the reader chose. The list may lack it, for a book may be gone or not be listed yet.
  const chosenId = signal<string | null>(null);
  accountId.subscribe((account) => {
    chosenId.value =
      account === null ? null : readStored(storage, currentBookKey(account), "currentBook", bookIdOf);
  });
  const current = computed(() => {
    const books = list.value;
    return books.find((book) => book.id === chosenId.value) ?? books.at(-1) ?? null;
  });
  return {
    current,
    others: computed(() => list.value.filter((book) => book.id !== current.value?.id)),
    choose: (bookId) => {
      const account = accountId.peek();
      if (account === null || !list.peek().some((book) => book.id === bookId)) {
        return;
      }
      chosenId.value = bookId;
      writeStored(storage, currentBookKey(account), { bookId });
    },
  };
}
