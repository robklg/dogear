// The search that the device keeps, and the check of what it reads back. Stored
// data can be changed by hand, so each part is checked.
import { isLanguageCode, type LanguageCode } from "./languages";
import type { Candidate, Recognition } from "./ports";
import { isRecord, isString } from "./shape";

/** What a search asked: the text, the language and the author that narrowed it. */
export interface Asked {
  readonly text: string;
  readonly language: LanguageCode | null;
  readonly author: string | null;
}

/** The search as the device keeps it. */
export interface StoredSearch {
  /** The account that searched. */
  readonly owner: string;
  /** When the search was kept, in milliseconds since the epoch. */
  readonly savedAt: number;
  /** The text in the field. */
  readonly text: string;
  readonly asked: Asked;
  readonly candidates: readonly Candidate[];
  /** The candidates of the ISBN that come first among them, and the ISBN. */
  readonly ahead: readonly Candidate[];
  readonly isbn: string | null;
  /** The last page that was loaded. */
  readonly page: number;
  readonly more: boolean;
  readonly unfound: Recognition | null;
}

type Guard = (value: unknown) => boolean;

function isNumber(value: unknown): value is number {
  return typeof value === "number" && Number.isFinite(value);
}

function isBoolean(value: unknown): value is boolean {
  return typeof value === "boolean";
}

function orNull(ok: Guard): Guard {
  return (value) => value === null || ok(value);
}

function isListOf(value: unknown, ok: Guard): boolean {
  return Array.isArray(value) && value.every(ok);
}

/** Whether each field that the record has passes its check. A field that is missing passes. */
function fieldsFit(data: Readonly<Record<string, unknown>>, checks: Readonly<Record<string, Guard>>): boolean {
  return Object.entries(checks).every(([key, ok]) => data[key] === undefined || ok(data[key]));
}

const candidateFields: Readonly<Record<string, Guard>> = {
  author: isString,
  translator: isString,
  publisher: isString,
  coverId: isString,
  year: isNumber,
  pageCount: isNumber,
  language: isLanguageCode,
};

const recognitionFields: Readonly<Record<string, Guard>> = {
  title: isString,
  author: isString,
  translator: isString,
  isbn: isString,
  language: isLanguageCode,
};

function isCandidate(data: unknown): data is Candidate {
  return (
    isRecord(data) &&
    isString(data["title"]) &&
    isListOf(data["authors"], isString) &&
    isListOf(data["otherPageCounts"], isNumber) &&
    fieldsFit(data, candidateFields)
  );
}

function isRecognition(data: unknown): data is Recognition {
  return isRecord(data) && fieldsFit(data, recognitionFields);
}

function isAsked(data: unknown): data is Asked {
  return (
    isRecord(data) &&
    isString(data["text"]) &&
    orNull(isLanguageCode)(data["language"]) &&
    orNull(isString)(data["author"])
  );
}

function hasHeader(data: Readonly<Record<string, unknown>>): boolean {
  return (
    isString(data["owner"]) &&
    isNumber(data["savedAt"]) &&
    isString(data["text"]) &&
    isNumber(data["page"]) &&
    isBoolean(data["more"])
  );
}

function isStoredSearch(data: unknown): data is StoredSearch {
  return (
    isRecord(data) &&
    hasHeader(data) &&
    isAsked(data["asked"]) &&
    isListOf(data["candidates"], isCandidate) &&
    isListOf(data["ahead"], isCandidate) &&
    orNull(isString)(data["isbn"]) &&
    orNull(isRecognition)(data["unfound"])
  );
}

/** The search that the data holds, or null when the data is not one. */
export function storedSearchOf(data: unknown): StoredSearch | null {
  return isStoredSearch(data) ? data : null;
}
