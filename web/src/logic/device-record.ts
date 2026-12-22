// What one account has on this device: its reading session, the writes that
// the core server has not answered, and the writes it rejected. The record is
// one value, so the browser's storage holds a state and its writes together.
import { isRejectionCode, type RejectionCode } from "./ports";
import { isRecord, isString } from "./shape";

interface Started {
  readonly id: string;
  readonly bookId: string;
  readonly startedAt: string;
}

interface Stopped extends Started {
  readonly stoppedAt: string;
}

/** The reading session on the device. A moment is an ISO 8601 date-time. */
export type DeviceReadingSession =
  | { readonly kind: "none" }
  | ({ readonly kind: "reading" } & Started)
  | ({ readonly kind: "awaitingSummary"; readonly draft: string; readonly scanned: boolean } & Stopped)
  | ({ readonly kind: "submitted"; readonly summary: string; readonly left: boolean } & Stopped);

/** A fact that the device recorded and the core server has not confirmed. */
export type PendingWrite =
  | {
      readonly kind: "start";
      readonly readingSessionId: string;
      readonly bookId: string;
      readonly startedAt: string;
    }
  | { readonly kind: "stop"; readonly readingSessionId: string; readonly stoppedAt: string }
  | {
      readonly kind: "summary";
      readonly readingSessionId: string;
      readonly text: string;
      readonly writtenAt: string;
    }
  | { readonly kind: "finish"; readonly bookId: string; readonly finishedAt: string };

export interface Rejection {
  readonly write: PendingWrite;
  readonly code: RejectionCode;
}

/** The version of the stored shape. A record of another version is read by code that knows it. */
const RECORD_VERSION = 1;

export interface DeviceRecord {
  readonly version: typeof RECORD_VERSION;
  readonly accountId: string;
  readonly readingSession: DeviceReadingSession;
  /** In the order in which the core server must receive them. */
  readonly outbox: readonly PendingWrite[];
  readonly rejections: readonly Rejection[];
}

/** The outcome of a write that the core server answered. */
export type Settlement =
  { readonly kind: "confirmed" } | { readonly kind: "rejected"; readonly code: RejectionCode };

// The reader can repair these by changing the text.
const SUMMARY_CONTENT_CODES: readonly RejectionCode[] = ["summary_blank", "summary_too_long"];

export function emptyRecord(accountId: string): DeviceRecord {
  return {
    version: RECORD_VERSION,
    accountId,
    readingSession: { kind: "none" },
    outbox: [],
    rejections: [],
  };
}

function moment(milliseconds: number): string {
  return new Date(milliseconds).toISOString();
}

// The core server refuses moments out of order, and the clock of a device can
// be set back, so a moment is never recorded before the one it follows.
function momentNotBefore(earlier: string, now: number): string {
  return moment(Math.max(now, Date.parse(earlier)));
}

function contentOf(write: PendingWrite): readonly string[] {
  switch (write.kind) {
    case "start":
      return [write.kind, write.readingSessionId, write.bookId, write.startedAt];
    case "stop":
      return [write.kind, write.readingSessionId, write.stoppedAt];
    case "summary":
      return [write.kind, write.readingSessionId, write.text, write.writtenAt];
    case "finish":
      return [write.kind, write.bookId, write.finishedAt];
  }
}

// A write is its whole content: a summary that the reader repaired and
// submitted again is another write than the one that was rejected.
function isSameWrite(one: PendingWrite, other: PendingWrite): boolean {
  const content = contentOf(other);
  return contentOf(one).every((part, index) => part === content[index]);
}

/** One reading session at a time: the next one starts after the summary is submitted. */
export function canStart(session: DeviceReadingSession): boolean {
  return session.kind === "none" || session.kind === "submitted";
}

export function startReading(
  record: DeviceRecord,
  readingSessionId: string,
  bookId: string,
  now: number,
): DeviceRecord {
  if (!canStart(record.readingSession)) {
    return record;
  }
  const startedAt = moment(now);
  return {
    ...record,
    readingSession: { kind: "reading", id: readingSessionId, bookId, startedAt },
    outbox: [...record.outbox, { kind: "start", readingSessionId, bookId, startedAt }],
  };
}

export function stopReading(record: DeviceRecord, now: number): DeviceRecord {
  const session = record.readingSession;
  if (session.kind !== "reading") {
    return record;
  }
  const stoppedAt = momentNotBefore(session.startedAt, now);
  return {
    ...record,
    readingSession: { ...session, kind: "awaitingSummary", stoppedAt, draft: "", scanned: false },
    outbox: [...record.outbox, { kind: "stop", readingSessionId: session.id, stoppedAt }],
  };
}

/** Whether the reader is done with photographing the pages: they go on to the summary, or back. */
export function markScanned(record: DeviceRecord, scanned: boolean): DeviceRecord {
  const session = record.readingSession;
  if (session.kind !== "awaitingSummary" || session.scanned === scanned) {
    return record;
  }
  return { ...record, readingSession: { ...session, scanned } };
}

/** The reader read a book to the end. */
export function finishBook(record: DeviceRecord, bookId: string, now: number): DeviceRecord {
  return { ...record, outbox: [...record.outbox, { kind: "finish", bookId, finishedAt: moment(now) }] };
}

export function changeDraft(record: DeviceRecord, draft: string): DeviceRecord {
  const session = record.readingSession;
  if (session.kind !== "awaitingSummary") {
    return record;
  }
  return { ...record, readingSession: { ...session, draft } };
}

export function submitSummary(record: DeviceRecord, now: number): DeviceRecord {
  const session = record.readingSession;
  if (session.kind !== "awaitingSummary") {
    return record;
  }
  const { id, bookId, startedAt, stoppedAt, draft } = session;
  const write: PendingWrite = {
    kind: "summary",
    readingSessionId: session.id,
    text: draft,
    writtenAt: momentNotBefore(session.stoppedAt, now),
  };
  return {
    ...record,
    readingSession: { kind: "submitted", id, bookId, startedAt, stoppedAt, summary: draft, left: false },
    outbox: [...record.outbox, write],
    rejections: record.rejections.filter(
      ({ write: rejected }) => rejected.kind !== "summary" || rejected.readingSessionId !== session.id,
    ),
  };
}

/**
 * The reader is done with the submitted reading session and left its screen.
 * The device records it, so a reload does not show the screen again.
 */
export function leaveSubmitted(record: DeviceRecord): DeviceRecord {
  const session = record.readingSession;
  if (session.kind !== "submitted" || session.left) {
    return record;
  }
  return { ...record, readingSession: { ...session, left: true } };
}

function afterRejection(
  session: DeviceReadingSession,
  write: PendingWrite,
  code: RejectionCode,
): DeviceReadingSession {
  if (session.kind === "reading" && write.kind === "start" && write.readingSessionId === session.id) {
    // The core server holds no such reading session, so the reader does not
    // go on reading in one. A reader who has stopped keeps what they made.
    return { kind: "none" };
  }
  if (
    session.kind === "submitted" &&
    write.kind === "summary" &&
    write.readingSessionId === session.id &&
    SUMMARY_CONTENT_CODES.includes(code)
  ) {
    const { id, bookId, startedAt, stoppedAt } = session;
    return { kind: "awaitingSummary", id, bookId, startedAt, stoppedAt, draft: write.text, scanned: true };
  }
  return session;
}

/**
 * Take an answered write out of the outbox, and keep the code of a rejection.
 * An answer to a write that is not in the outbox changes nothing: another tab
 * has settled the write, or the reader has replaced it.
 */
export function settle(record: DeviceRecord, write: PendingWrite, settlement: Settlement): DeviceRecord {
  const outbox = record.outbox.filter((pending) => !isSameWrite(pending, write));
  if (outbox.length === record.outbox.length) {
    return record;
  }
  if (settlement.kind === "confirmed") {
    return { ...record, outbox };
  }
  return {
    ...record,
    readingSession: afterRejection(record.readingSession, write, settlement.code),
    outbox,
    rejections: [...record.rejections, { write, code: settlement.code }],
  };
}

/** A text that is the same for the same write and differs between the rejections of a record. */
export function rejectionKey(rejection: Rejection): string {
  return JSON.stringify(contentOf(rejection.write));
}

export function dismiss(record: DeviceRecord, rejection: Rejection): DeviceRecord {
  return {
    ...record,
    rejections: record.rejections.filter((other) => !isSameWrite(other.write, rejection.write)),
  };
}

/** Reading time as a derived value of the recorded moments. No timer counts it. */
export function elapsedMilliseconds(session: DeviceReadingSession, now: number): number {
  if (session.kind === "none") {
    return 0;
  }
  const end = session.kind === "reading" ? now : Date.parse(session.stoppedAt);
  return Math.max(0, end - Date.parse(session.startedAt));
}

function isMoment(value: unknown): value is string {
  return isString(value) && !Number.isNaN(Date.parse(value));
}

type StoredValue = Readonly<Record<string, unknown>>;

// One parser for each kind. A kind without a parser does not compile, so a
// new kind cannot be written to the storage and then not be read from it.
type ParserOfEachKind<Stored extends { readonly kind: string }> = {
  readonly [Kind in Stored["kind"]]: (value: StoredValue) => Extract<Stored, { kind: Kind }> | null;
};

function parserOf<Stored extends { readonly kind: string }>(
  parsers: ParserOfEachKind<Stored>,
  value: unknown,
): Stored | null {
  if (!isRecord(value)) {
    return null;
  }
  const kind = value["kind"];
  const kinds: readonly Stored["kind"][] = Object.keys(parsers);
  const known = kinds.find((name) => name === kind);
  return known === undefined ? null : parsers[known](value);
}

function startedOf({ id, bookId, startedAt }: StoredValue): Started | null {
  return isString(id) && isString(bookId) && isMoment(startedAt) ? { id, bookId, startedAt } : null;
}

function stoppedOf(value: StoredValue): Stopped | null {
  const started = startedOf(value);
  const { stoppedAt } = value;
  return started !== null && isMoment(stoppedAt) ? { ...started, stoppedAt } : null;
}

const readingSessionParsers: ParserOfEachKind<DeviceReadingSession> = {
  none: () => ({ kind: "none" }),
  reading: (value) => {
    const started = startedOf(value);
    return started === null ? null : { kind: "reading", ...started };
  },
  awaitingSummary: (value) => {
    const stopped = stoppedOf(value);
    const { draft } = value;
    // A record without the mark is of a reader who is at the summary.
    const scanned = "scanned" in value ? value["scanned"] : true;
    return stopped !== null && isString(draft) && typeof scanned === "boolean"
      ? { kind: "awaitingSummary", ...stopped, draft, scanned }
      : null;
  },
  submitted: (value) => {
    const stopped = stoppedOf(value);
    const { summary } = value;
    // A record from before the mark was kept holds none: the reader has not left.
    const left = "left" in value ? value["left"] : false;
    return stopped !== null && isString(summary) && typeof left === "boolean"
      ? { kind: "submitted", ...stopped, summary, left }
      : null;
  },
};

function readingSessionOf(value: unknown): DeviceReadingSession | null {
  return parserOf(readingSessionParsers, value);
}

const writeParsers: ParserOfEachKind<PendingWrite> = {
  start: ({ readingSessionId, bookId, startedAt }) =>
    isString(readingSessionId) && isString(bookId) && isMoment(startedAt)
      ? { kind: "start", readingSessionId, bookId, startedAt }
      : null,
  stop: ({ readingSessionId, stoppedAt }) =>
    isString(readingSessionId) && isMoment(stoppedAt) ? { kind: "stop", readingSessionId, stoppedAt } : null,
  summary: ({ readingSessionId, text, writtenAt }) =>
    isString(readingSessionId) && isString(text) && isMoment(writtenAt)
      ? { kind: "summary", readingSessionId, text, writtenAt }
      : null,
  finish: ({ bookId, finishedAt }) =>
    isString(bookId) && isMoment(finishedAt) ? { kind: "finish", bookId, finishedAt } : null,
};

function writeOf(value: unknown): PendingWrite | null {
  return parserOf(writeParsers, value);
}

function rejectionOf(value: unknown): Rejection | null {
  if (!isRecord(value)) {
    return null;
  }
  const write = writeOf(value["write"]);
  const code = value["code"];
  return write !== null && isRejectionCode(code) ? { write, code } : null;
}

function itemsOf<Item>(value: unknown, itemOf: (item: unknown) => Item | null): (Item | null)[] | null {
  return Array.isArray(value) ? value.map(itemOf) : null;
}

/**
 * A record as the browser's storage holds it, with the moment of its last
 * change in milliseconds by the clock of the device. Tabs share the stored
 * record, and of two records the one with the later change wins.
 */
export interface StoredRecord {
  readonly record: DeviceRecord;
  readonly changedAt: number;
}

export function storedForm({ record, changedAt }: StoredRecord): DeviceRecord & { readonly changedAt: number } {
  return { ...record, changedAt };
}

/** The stored record in stored data. A record without a moment of its last change counts as the earliest. */
export function parseStoredRecord(value: unknown, accountId: string): StoredRecord | null {
  const record = parseRecord(value, accountId);
  if (record === null) {
    return null;
  }
  const changedAt = isRecord(value) ? value["changedAt"] : undefined;
  return { record, changedAt: typeof changedAt === "number" && Number.isFinite(changedAt) ? changedAt : 0 };
}

/** The record in stored data, or null when the data is not a record of this account and version. */
export function parseRecord(value: unknown, accountId: string): DeviceRecord | null {
  if (!isRecord(value) || value["version"] !== RECORD_VERSION || value["accountId"] !== accountId) {
    return null;
  }
  const readingSession = readingSessionOf(value["readingSession"]);
  const outbox = itemsOf(value["outbox"], writeOf);
  const rejections = itemsOf(value["rejections"], rejectionOf);
  if (readingSession === null || outbox === null || rejections === null) {
    return null;
  }
  const writes = outbox.filter((write) => write !== null);
  if (writes.length < outbox.length) {
    return null;
  }
  // A rejection is a message to the reader, so one that cannot be read is
  // dropped. A reading session or a write is a fact, so without it no record is read.
  return {
    version: RECORD_VERSION,
    accountId,
    readingSession,
    outbox: writes,
    rejections: rejections.filter((rejection) => rejection !== null),
  };
}
