// The finished books that the core server answered last, as the device keeps
// them for an account, so that each stands on its shelf without the core server.
import type { FinishedBook, KeyValueStorage, Statistic } from "./ports";
import { isRecord, isString } from "./shape";
import { readStored, removeStored, writeStored } from "./stored";

/** A finished book as the device keeps it. */
export interface KeptFinishedBook extends FinishedBook {
  /** The entry is not whole: the core server lacked something of the book as it was asked, or has since. */
  readonly awaited?: true;
}

/** Where the browser's storage holds the finished books of an account. */
function finishedBooksKey(accountId: string): string {
  return `dogear.finishedBooks.${accountId}`;
}

function isStatistic(value: unknown): value is Statistic {
  return isRecord(value) && isString(value["key"]) && typeof value["value"] === "number";
}

function isFinishedBook(value: unknown): value is FinishedBook {
  if (!isRecord(value)) {
    return false;
  }
  const { bookId, finishedAt, statistics } = value;
  return isString(bookId) && isString(finishedAt) && Array.isArray(statistics) && statistics.every(isStatistic);
}

function finishedBooksOf(data: unknown): readonly KeptFinishedBook[] | null {
  return Array.isArray(data) && data.every(isFinishedBook) ? data : null;
}

/** The kept finished books, or null when the device holds none for the account. */
export function storedFinishedBooks(storage: KeyValueStorage, accountId: string): readonly KeptFinishedBook[] | null {
  return readStored(storage, finishedBooksKey(accountId), "finishedBooks", finishedBooksOf);
}

export function keepFinishedBooks(
  storage: KeyValueStorage,
  accountId: string,
  finishedBooks: readonly KeptFinishedBook[],
): void {
  writeStored(storage, finishedBooksKey(accountId), finishedBooks);
}

export function forgetFinishedBooks(storage: KeyValueStorage, accountId: string): void {
  removeStored(storage, finishedBooksKey(accountId));
}
