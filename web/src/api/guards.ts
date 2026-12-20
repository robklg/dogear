// Whether data from the network has the shape that the HTTP contract promises.
// The generated types describe the contract; they do not check an answer.
import { isRecord, isString } from "../logic/shape";
import type { Account, Assessment, Book, ReadingSession, Summary } from "./generated/client.schemas";

type Guard<Data> = (data: unknown) => data is Data;

function isAbsentOr<Data>(isData: Guard<Data>, data: unknown): boolean {
  return data === undefined || isData(data);
}

export function isNoContent(data: unknown): data is undefined {
  return data === undefined;
}

export function isAccount(data: unknown): data is Account {
  return (
    isRecord(data) &&
    isString(data["id"]) &&
    isString(data["name"]) &&
    (data["role"] === "reader" || data["role"] === "parent")
  );
}

export function isBook(data: unknown): data is Book {
  return (
    isRecord(data) &&
    isString(data["id"]) &&
    isString(data["title"]) &&
    isString(data["language"]) &&
    isAbsentOr((count) => typeof count === "number", data["pageCount"])
  );
}

export function isBookList(data: unknown): data is { books: Book[] } {
  const books = isRecord(data) ? data["books"] : undefined;
  return Array.isArray(books) && books.every(isBook);
}

function isSummary(data: unknown): data is Summary {
  return isRecord(data) && isString(data["text"]) && isString(data["writtenAt"]);
}

function isAssessment(data: unknown): data is Assessment {
  return isRecord(data) && typeof data["score"] === "number";
}

export function isReadingSession(data: unknown): data is ReadingSession {
  return (
    isRecord(data) &&
    isString(data["id"]) &&
    isString(data["bookId"]) &&
    isString(data["startedAt"]) &&
    (data["state"] === "reading" ||
      data["state"] === "awaiting_summary" ||
      data["state"] === "completed") &&
    isAbsentOr(isString, data["stoppedAt"]) &&
    isAbsentOr(isSummary, data["summary"]) &&
    isAbsentOr(isAssessment, data["assessment"])
  );
}
