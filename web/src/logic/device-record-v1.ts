// The record as version 1 stored it: the reading session that the device
// showed, and one queue of writes for all. Its key is another one than that of
// version 2, so a tab that still runs the earlier build works on, and what it
// stores is taken over again.
import {
  acceptedText,
  canStart,
  changedAtOf,
  emptyRecord,
  everyItemOf,
  isMoment,
  readingSessionOf,
  type Confirmed,
  type HeldFinish,
  type HeldSession,
  type StoredRecord,
} from "./device-record";
import { isRecord, isString } from "./shape";

type Facts = Pick<HeldSession, "bookId" | "startedAt" | "stoppedAt" | "summary">;

/** One write of the queue, as the fact that it tells of a reading session. */
interface SessionWrite {
  readonly id: string;
  readonly facts: Partial<Facts>;
  /** What the core server had confirmed before it. */
  readonly after: Confirmed;
}

type Write = { readonly session: SessionWrite } | { readonly finish: HeldFinish };

const NOTHING: Facts = { bookId: null, startedAt: null, stoppedAt: null, summary: null };
const confirmedInOrder: readonly Confirmed[] = ["none", "start", "stop", "summary"];

function writeOf(value: unknown): Write | null {
  if (!isRecord(value)) {
    return null;
  }
  const { kind, readingSessionId: id, bookId, startedAt, stoppedAt, text, writtenAt, finishedAt } = value;
  if (kind === "finish") {
    return isString(bookId) && isMoment(finishedAt) ? { finish: { bookId, finishedAt, refusal: null } } : null;
  }
  if (!isString(id)) {
    return null;
  }
  if (kind === "start" && isString(bookId) && isMoment(startedAt)) {
    return { session: { id, facts: { bookId, startedAt }, after: "none" } };
  }
  if (kind === "stop" && isMoment(stoppedAt)) {
    return { session: { id, facts: { stoppedAt }, after: "start" } };
  }
  if (kind === "summary" && isString(text) && isMoment(writtenAt)) {
    return { session: { id, facts: { summary: { text: acceptedText(text), writtenAt } }, after: "stop" } };
  }
  return null;
}

function heldOf(id: string, facts: Facts, confirmed: Confirmed): HeldSession {
  return {
    id,
    ...facts,
    draft: "",
    scanned: true,
    left: true,
    setAside: false,
    confirmed,
    stopPassed: false,
    refusal: null,
  };
}

/** The reading session that the device showed, or undefined when it cannot be read. Null: it showed none. */
function shownOf(value: unknown): HeldSession | null | undefined {
  if (!isRecord(value)) {
    return undefined;
  }
  const { kind, id, bookId, startedAt, stoppedAt, draft, summary } = value;
  if (kind === "none") {
    return null;
  }
  if (!isString(id) || !isString(bookId) || !isMoment(startedAt)) {
    return undefined;
  }
  const started = { ...NOTHING, bookId, startedAt };
  if (kind === "reading") {
    return { ...heldOf(id, started, "start"), scanned: false, left: false };
  }
  if (!isMoment(stoppedAt)) {
    return undefined;
  }
  // A record from before a mark was kept holds none: the reader was at the summary, or has not left.
  const scanned = "scanned" in value ? value["scanned"] : true;
  const left = "left" in value ? value["left"] : false;
  if (kind === "awaitingSummary" && isString(draft) && typeof scanned === "boolean") {
    return { ...heldOf(id, { ...started, stoppedAt }, "stop"), draft: acceptedText(draft), scanned, left: false };
  }
  if (kind === "submitted" && isString(summary) && typeof left === "boolean") {
    // The record kept the moment of writing in the queue alone. The stop is the earliest that it can be.
    const written = { text: summary, writtenAt: stoppedAt };
    return { ...heldOf(id, { ...started, stoppedAt, summary: written }, "summary"), left };
  }
  return undefined;
}

function earliest(one: Confirmed, other: Confirmed): Confirmed {
  return confirmedInOrder.indexOf(one) < confirmedInOrder.indexOf(other) ? one : other;
}

/** The reading session with the facts of its writes, which the core server has not confirmed. */
function withWrites(shown: HeldSession | null, id: string, writes: readonly SessionWrite[]): HeldSession | null {
  // The draft holds the text of a refused summary.
  const isDraft = shown?.summary === null;
  const told = writes.filter((write) => write.id === id && !(isDraft && write.after === "stop"));
  const facts = told.reduce((known, write) => ({ ...known, ...write.facts }), NOTHING);
  if (shown === null) {
    // A start or a stop without a summary is no work that the reader can hand in.
    return facts.summary === null
      ? null
      : heldOf(id, facts, told.map(({ after }) => after).reduce(earliest, "summary"));
  }
  return {
    ...shown,
    summary: facts.summary ?? shown.summary,
    confirmed: told.map(({ after }) => after).reduce(earliest, shown.confirmed),
  };
}

/** The record of version 1 in stored data as one of this version, or null when the data is none of this account. */
export function parseVersion1(value: unknown, accountId: string): StoredRecord | null {
  if (!isRecord(value) || value["version"] !== 1 || value["accountId"] !== accountId) {
    return null;
  }
  const shown = shownOf(value["readingSession"]);
  const queued = everyItemOf(value["outbox"], writeOf);
  const { rejections } = value;
  if (shown === undefined || queued === null || !Array.isArray(rejections)) {
    return null;
  }
  // A refused write is sent once more: what follows from its refusal is decided now.
  const refused = rejections
    .map((rejection: unknown) => (isRecord(rejection) ? writeOf(rejection["write"]) : null))
    .filter((write) => write !== null);
  const writes = [...refused, ...queued];
  const ofSessions = writes.flatMap((write) => ("session" in write ? [write.session] : []));
  const ids = new Set([...ofSessions.map(({ id }) => id), ...(shown === null ? [] : [shown.id])]);
  const sessions = [...ids]
    .map((id) => withWrites(shown?.id === id ? shown : null, id, ofSessions))
    .filter((session) => session !== null);
  const finishes = writes.flatMap((write) => ("finish" in write ? [write.finish] : []));
  const record = { ...emptyRecord(accountId), shownId: shown?.id ?? null, sessions, finishes };
  return { record, changedAt: changedAtOf(value) };
}

function progressOf({ stoppedAt, summary }: HeldSession): number {
  return summary !== null ? 2 : stoppedAt !== null ? 1 : 0;
}

/** Of two states of one reading session, the one in which the reader came further; then the later one. */
function further(held: HeldSession, earlier: HeldSession, isLater: boolean): HeldSession {
  const difference = progressOf(earlier) - progressOf(held);
  if (difference < 0 || (difference === 0 && !(isLater && earlier.summary === null))) {
    return held;
  }
  // The queue of version 1 dropped each fact that the core server had confirmed.
  return {
    ...earlier,
    bookId: earlier.bookId ?? held.bookId,
    startedAt: earlier.startedAt ?? held.startedAt,
    stoppedAt: earlier.stoppedAt ?? held.stoppedAt,
    // Version 1 holds no goals.
    ...(held.goals === undefined ? {} : { goals: held.goals }),
  };
}

/** The record with what a record of version 1 holds besides. */
export function withVersion1(current: StoredRecord | null, version1: StoredRecord): StoredRecord {
  if (current === null) {
    return version1;
  }
  const { record } = current;
  const { record: earlier } = version1;
  const isLater = version1.changedAt > current.changedAt;
  const known = record.sessions.map((session) => {
    const other = earlier.sessions.find(({ id }) => id === session.id);
    return other === undefined ? session : further(session, other, isLater);
  });
  const added = earlier.sessions.filter(({ id }) => !record.sessions.some((session) => session.id === id));
  const finishes = earlier.finishes.filter(
    ({ bookId, finishedAt }) =>
      !record.finishes.some((finish) => finish.bookId === bookId && finish.finishedAt === finishedAt),
  );
  const isFree = canStart(readingSessionOf(record));
  return {
    record: {
      ...record,
      shownId: isFree && added.some(({ id }) => id === earlier.shownId) ? earlier.shownId : record.shownId,
      sessions: [...known, ...added],
      finishes: [...record.finishes, ...finishes],
    },
    changedAt: Math.max(current.changedAt, version1.changedAt),
  };
}
