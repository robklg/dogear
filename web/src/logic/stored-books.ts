// The books that the core server listed last, as the device keeps them for an
// account, so that a reader can start reading without the core server.
import { isLanguageCode } from "./languages";
import type { Book, KeyValueStorage } from "./ports";
import { isRecord, isString } from "./shape";
import { readStored, removeStored, writeStored } from "./stored";

/** Where the browser's storage holds the books of an account. */
export function booksKey(accountId: string): string {
  return `dogear.books.${accountId}`;
}

function isBook(value: unknown): value is Book {
  if (!isRecord(value)) {
    return false;
  }
  const { id, title, language, author, pageCount, hasCover } = value;
  return (
    isString(id) &&
    isString(title) &&
    isLanguageCode(language) &&
    (author === undefined || isString(author)) &&
    (pageCount === undefined || typeof pageCount === "number") &&
    typeof hasCover === "boolean"
  );
}

// An earlier version also kept the books of others for a parent, each with the names of their accounts.
function isOfAnother(value: unknown): boolean {
  return isRecord(value) && value["belongsTo"] !== undefined;
}

function booksOf(data: unknown): readonly Book[] | null {
  return Array.isArray(data) && data.every(isBook) ? data.filter((book) => !isOfAnother(book)) : null;
}

/** The kept books, or null when the device holds none for the account. */
export function storedBooks(storage: KeyValueStorage, accountId: string): readonly Book[] | null {
  return readStored(storage, booksKey(accountId), "books", booksOf);
}

export function keepBooks(storage: KeyValueStorage, accountId: string, books: readonly Book[]): void {
  writeStored(storage, booksKey(accountId), books);
}

export function forgetBooks(storage: KeyValueStorage, accountId: string): void {
  removeStored(storage, booksKey(accountId));
}
