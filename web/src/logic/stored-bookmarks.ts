// The bookmarks and the retellings that the core server answered last, as the
// device keeps them for an account, so that a book opens without the core server.
import type { Bookmark, KeyValueStorage } from "./ports";
import { isRecord, isString } from "./shape";
import { readStored, removeStored, writeStored } from "./stored";

/** Where the browser's storage holds the bookmarks of an account. */
function bookmarksKey(accountId: string): string {
  return `dogear.bookmarks.${accountId}`;
}

/** Where the browser's storage holds the retellings of an account, each by its reading session and language. */
function retellingsKey(accountId: string): string {
  return `dogear.retellings.${accountId}`;
}

type Retellings = Readonly<Record<string, string>>;

function isOptionalNumber(value: unknown): boolean {
  return value === undefined || typeof value === "number";
}

function isScore(value: unknown): boolean {
  return isRecord(value) && (value["unit"] === "stars" || value["unit"] === "points") && typeof value["amount"] === "number";
}

function isReadingTime(value: unknown): boolean {
  return isRecord(value) && typeof value["minutes"] === "number" && typeof value["asked"] === "boolean";
}

function isBookmark(value: unknown): value is Bookmark {
  if (!isRecord(value)) {
    return false;
  }
  const { bookId, readingSessionId, startedAt, stoppedAt, lastPage, wordsRead, hasStory } = value;
  const { score, openQuestions, readingTime } = value;
  return (
    (readingTime === undefined || isReadingTime(readingTime)) &&
    (score === undefined || isScore(score)) &&
    (openQuestions === undefined || typeof openQuestions === "boolean") &&
    isString(bookId) &&
    isString(readingSessionId) &&
    isString(startedAt) &&
    isString(stoppedAt) &&
    isOptionalNumber(lastPage) &&
    isOptionalNumber(wordsRead) &&
    typeof hasStory === "boolean"
  );
}

function bookmarksOf(data: unknown): readonly Bookmark[] | null {
  return Array.isArray(data) && data.every(isBookmark) ? data : null;
}

function isRetellings(value: unknown): value is Retellings {
  return isRecord(value) && Object.values(value).every(isString);
}

function retellingsOf(data: unknown): Retellings | null {
  return isRetellings(data) ? data : null;
}

/** The kept bookmarks, or null when the device holds none for the account. */
export function storedBookmarks(storage: KeyValueStorage, accountId: string): readonly Bookmark[] | null {
  return readStored(storage, bookmarksKey(accountId), "bookmarks", bookmarksOf);
}

export function keepBookmarks(storage: KeyValueStorage, accountId: string, bookmarks: readonly Bookmark[]): void {
  writeStored(storage, bookmarksKey(accountId), bookmarks);
}

function allRetellings(storage: KeyValueStorage, accountId: string): Retellings {
  return readStored(storage, retellingsKey(accountId), "retellings", retellingsOf) ?? {};
}

export function storedRetelling(
  storage: KeyValueStorage,
  accountId: string,
  readingSessionId: string,
  language: string,
): string | null {
  return allRetellings(storage, accountId)[`${readingSessionId} ${language}`] ?? null;
}

/** Keep the retelling, and drop those of reading sessions that are no bookmark now. */
export function keepRetelling(
  storage: KeyValueStorage,
  accountId: string,
  readingSessionId: string,
  language: string,
  text: string,
  bookmarked: ReadonlySet<string>,
): void {
  const kept = Object.entries(allRetellings(storage, accountId)).filter(([key]) =>
    bookmarked.has(key.split(" ")[0] ?? ""),
  );
  writeStored(storage, retellingsKey(accountId), {
    ...Object.fromEntries(kept),
    [`${readingSessionId} ${language}`]: text,
  });
}

export function forgetBookmarks(storage: KeyValueStorage, accountId: string): void {
  removeStored(storage, bookmarksKey(accountId));
  removeStored(storage, retellingsKey(accountId));
}
