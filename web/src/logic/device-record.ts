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
  | ({ readonly kind: "awaitingSummary"; readonly draft: string } & Stopped)
  | ({ readonly kind: "submitted"; readonly summary: string } & Stopped);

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
    };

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
    readingSession: { ...session, kind: "awaitingSummary", stoppedAt, draft: "" },
    outbox: [...record.outbox, { kind: "stop", readingSessionId: session.id, stoppedAt }],
  };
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
  const { draft, ...stopped } = session;
  const write: PendingWrite = {
    kind: "summary",
    readingSessionId: session.id,
    text: draft,
    writtenAt: momentNotBefore(session.stoppedAt, now),
  };
  return {
    ...record,
    readingSession: { ...stopped, kind: "submitted", summary: draft },
    outbox: [...record.outbox, write],
    rejections: record.rejections.filter(
      ({ write: rejected }) => rejected.kind !== "summary" || rejected.readingSessionId !== session.id,
    ),
  };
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
    return { kind: "awaitingSummary", id, bookId, startedAt, stoppedAt, draft: write.text };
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

function readingSessionOf(value: unknown): DeviceReadingSession | null {
  if (!isRecord(value)) {
    return null;
  }
  const { kind, id, bookId, startedAt, stoppedAt, draft, summary } = value;
  if (kind === "none") {
    return { kind };
  }
  if (!isString(id) || !isString(bookId) || !isMoment(startedAt)) {
    return null;
  }
  if (kind === "reading") {
    return { kind, id, bookId, startedAt };
  }
  if (!isMoment(stoppedAt)) {
    return null;
  }
  if (kind === "awaitingSummary" && isString(draft)) {
    return { kind, id, bookId, startedAt, stoppedAt, draft };
  }
  if (kind === "submitted" && isString(summary)) {
    return { kind, id, bookId, startedAt, stoppedAt, summary };
  }
  return null;
}

function writeOf(value: unknown): PendingWrite | null {
  if (!isRecord(value)) {
    return null;
  }
  const { kind, readingSessionId, bookId, startedAt, stoppedAt, text, writtenAt } = value;
  if (!isString(readingSessionId)) {
    return null;
  }
  if (kind === "start" && isString(bookId) && isMoment(startedAt)) {
    return { kind, readingSessionId, bookId, startedAt };
  }
  if (kind === "stop" && isMoment(stoppedAt)) {
    return { kind, readingSessionId, stoppedAt };
  }
  if (kind === "summary" && isString(text) && isMoment(writtenAt)) {
    return { kind, readingSessionId, text, writtenAt };
  }
  return null;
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
