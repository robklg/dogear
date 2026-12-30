// What one account has on this device: its reading sessions, each with how far
// the core server has confirmed it, and the finished books. The record is one
// value, so the browser's storage holds a reading session and what is still to
// send of it together.
import { isBetweenNumbers, isBetweenPhotos } from "./missing-pages";
import {
  isRejectionCode,
  type MissingBetweenPhotos,
  type MissingPages,
  type MissingPlace,
  type NamedWord,
  type ReadingInterval,
  type RecordedReadingSession,
  type RejectionCode,
  type SessionOperation,
  type UnfinishedReadingSession,
} from "./ports";
import { intervalsOf, pausesOf, timerMilliseconds, type Pause } from "./timer";
import type { LanguageCode } from "./languages";
import {
  answerOf,
  completionOf,
  isSameQuestion,
  readingTimeOf,
  type HeldAnswer,
  type HeldCompletion,
  type HeldReadingTime,
} from "./quiz-record";
import { recoveryOf } from "./recovery";
import { isRecord, isString } from "./shape";
import { skillsOf, type Skill } from "./skills";
import { canHandIn } from "./summary-room";
import type { Choice } from "./unknown-words";
import { wordWays } from "./ports";

interface Started {
  readonly id: string;
  readonly bookId: string;
  readonly startedAt: string;
  /** Present once the reader read on. */
  readonly pauses?: readonly Pause[];
}

type Mutable<Value> = { -readonly [Property in keyof Value]: Value[Property] };

/** The most reading intervals of one reading session: the bound of the HTTP contract. */
export const MOST_INTERVALS = 1000;

interface Stopped extends Started {
  readonly stoppedAt: string;
}

/** The reading session that the screens show. A moment is an ISO 8601 date-time. */
export type DeviceReadingSession =
  | { readonly kind: "none" }
  | ({ readonly kind: "reading" } & Started)
  /** The timer stands and the reader is on the reading screen. */
  | ({ readonly kind: "paused" } & Stopped)
  | ({
      readonly kind: "awaitingSummary";
      readonly draft: string;
      readonly scanned: boolean;
      /** The missing pages that the reader called fine, if any. */
      readonly fineMissing?: readonly MissingPages[];
      readonly fineBetweenPhotos?: readonly MissingBetweenPhotos[];
      /** Present where the reader is asked for unknown words. */
      readonly asksWords?: true;
      readonly words?: readonly NamedWord[];
      readonly wordsLeftOut?: readonly string[];
      /** Present once the reader is done with naming words. */
      readonly wordsDone?: true;
    } & Stopped)
  /** `draft` is set while the reader, who skipped the summary, can still write it. */
  | ({
      readonly kind: "submitted";
      readonly summary: string;
      readonly left: boolean;
      readonly draft?: string;
    } & Stopped);

/** A fact that the device recorded and the core server has not confirmed. */
export type PendingWrite =
  | {
      readonly kind: "start";
      readonly readingSessionId: string;
      readonly bookId: string;
      readonly startedAt: string;
      readonly goals?: readonly Skill[];
    }
  | { readonly kind: "stop"; readonly readingSessionId: string; readonly stoppedAt: string }
  /** The whole list of reading intervals. It takes the place of the stop where the reader paused. */
  | { readonly kind: "timer"; readonly readingSessionId: string; readonly intervals: readonly ReadingInterval[] }
  | {
      readonly kind: "summary";
      readonly readingSessionId: string;
      readonly text: string;
      readonly writtenAt: string;
      readonly intervals?: readonly ReadingInterval[];
      readonly unknownWords?: readonly NamedWord[];
    }
  | { readonly kind: "finish"; readonly bookId: string; readonly finishedAt: string }
  /** The reader discarded the reading session. */
  | { readonly kind: "discard"; readonly readingSessionId: string }
  | ({ readonly kind: "pagesComplete" } & HeldCompletion)
  | ({ readonly kind: "answer" } & HeldAnswer)
  | ({ readonly kind: "readingTime" } & HeldReadingTime);

const operationOf = {
  start: "startReadingSession",
  stop: "stopReading",
  timer: "recordTimer",
  summary: "submitSummary",
  finish: "finishBook",
  discard: "discardReadingSession",
  pagesComplete: "requestAssessment",
  answer: "answerQuestion",
  readingTime: "stateReadingTime",
} as const satisfies Readonly<Record<PendingWrite["kind"], SessionOperation>>;

/** The facts of a reading session, in the order in which the core server takes them. */
const steps = ["start", "stop", "summary"] as const;

export type Step = (typeof steps)[number];

/** The last fact that the core server confirmed. */
export type Confirmed = "none" | Step;

const confirmedInOrder: readonly Confirmed[] = ["none", ...steps];

function rankOf(confirmed: Confirmed): number {
  return confirmedInOrder.indexOf(confirmed);
}

/** Why the core server refused a fact. */
export interface Refusal {
  readonly step: Step;
  readonly code: RejectionCode;
  /** Whether the app no longer repeats the write: the reader decides. */
  readonly final: boolean;
  /** Whether the reader dismissed its message. */
  readonly dismissed: boolean;
}

/** A reading session with all that the device knows of it. */
export interface HeldSession {
  readonly id: string;
  /** The book and the start are missing only where an earlier version of the record had dropped them. */
  readonly bookId: string | null;
  readonly startedAt: string | null;
  /** The last stop. Missing while the reader reads. */
  readonly stoppedAt: string | null;
  /** The pauses between its reading intervals. Missing while there is one interval. */
  readonly pauses?: readonly Pause[];
  /** Set while the timer stands and the reader is on the reading screen. */
  readonly paused?: true;
  /**
   * How many moments of the timer the core server confirmed: each start and each stop. Missing where
   * `confirmed` alone tells it.
   */
  readonly confirmedMoments?: number;
  /** The goals in effect at its start. Missing while there are none. */
  readonly goals?: readonly Skill[];
  readonly draft: string;
  /** Whether the reader is done with photographing the pages. */
  readonly scanned: boolean;
  /** The missing pages that the reader called fine. Missing while there are none. */
  readonly fineMissing?: readonly MissingPages[];
  /**
   * The same for places between photos without page numbers. It is a field of its own, because an
   * earlier version of the app reads no reading session with an item in `fineMissing` that it does not know.
   */
  readonly fineBetweenPhotos?: readonly MissingBetweenPhotos[];
  /** The unknown words that the reader selected. Missing while there are none. */
  readonly words?: readonly NamedWord[];
  /** Those that they deselected. Missing while there are none. */
  readonly wordsLeftOut?: readonly string[];
  /** Set once the reader is done with naming words. */
  readonly wordsDone?: boolean;
  /** The summary that the reader handed in, or null. An empty text: handed in without a summary. */
  readonly summary: { readonly text: string; readonly writtenAt: string } | null;
  /**
   * Set where the reader skipped the summary and can still write it, until a question has an answer. The device
   * keeps the reading session meanwhile.
   */
  readonly skipped?: true;
  /** Whether the reader left the screen of the submitted reading session. */
  readonly left: boolean;
  /** Whether the reader will finish it later, so it shows no screen. */
  readonly setAside: boolean;
  readonly confirmed: Confirmed;
  /** Whether the core server answered the stop with a reading session that is past it. */
  readonly stopPassed: boolean;
  readonly refusal: Refusal | null;
  /** Set once the device has recorded that the pages are complete. */
  readonly pagesTold?: boolean;
}

/** A book that the reader read to the end, until the core server has answered. */
export interface HeldFinish {
  readonly bookId: string;
  readonly finishedAt: string;
  readonly refusal: RejectionCode | null;
}

/** The version of the stored shape. `device-record-v1.ts` reads the version before it. */
const RECORD_VERSION = 2;

export interface DeviceRecord {
  readonly version: typeof RECORD_VERSION;
  readonly accountId: string;
  /** The reading session that the reader worked on last, or null. */
  readonly shownId: string | null;
  /** In the order in which they started. */
  readonly sessions: readonly HeldSession[];
  readonly finishes: readonly HeldFinish[];
  /** The reading sessions that the reader discarded, until the core server has answered. */
  readonly discards: readonly string[];
  /** The complete pages that the core server has not answered. */
  readonly completions: readonly HeldCompletion[];
  /** The answers that the core server has not answered. */
  readonly answers: readonly HeldAnswer[];
  /** The stated reading times that the core server has not answered, one for each reading session. */
  readonly readingTimes: readonly HeldReadingTime[];
}

/** The outcome of a write that the core server answered. */
export type Settlement =
  { readonly kind: "confirmed" } | { readonly kind: "rejected"; readonly code: RejectionCode };

/** A refusal that the reader is told of. */
export interface Rejection {
  /** Differs between the refusals of a record, and stays the same for the same one. */
  readonly key: string;
  readonly kind: PendingWrite["kind"];
  /** The reading session, or null for a finished book. */
  readonly readingSessionId: string | null;
  readonly code: RejectionCode;
}

export function emptyRecord(accountId: string): DeviceRecord {
  const empty = { sessions: [], finishes: [], discards: [], completions: [], answers: [], readingTimes: [] };
  return { version: RECORD_VERSION, accountId, shownId: null, ...empty };
}

function moment(milliseconds: number): string {
  return new Date(milliseconds).toISOString();
}

// The core server refuses moments out of order, and the clock of a device can
// be set back, so a moment is never recorded before the one it follows.
function momentNotBefore(earlier: string, now: number): string {
  return moment(Math.max(now, Date.parse(earlier)));
}

/** The reading session as the screens show it, or null for one that lacks a fact they need. */
function asShown(session: HeldSession): Exclude<DeviceReadingSession, { readonly kind: "none" }> | null {
  const { id, bookId, startedAt, stoppedAt, summary, left } = session;
  if (bookId === null || startedAt === null) {
    return null;
  }
  const { pauses, paused } = session;
  const started = { id, bookId, startedAt, ...(pauses === undefined ? {} : { pauses }) };
  if (stoppedAt === null) {
    return summary === null ? { kind: "reading", ...started } : null;
  }
  if (summary !== null) {
    const open = session.skipped === true ? { draft: session.draft } : {};
    return { kind: "submitted", ...started, stoppedAt, summary: summary.text, left, ...open };
  }
  return paused === true
    ? { kind: "paused", ...started, stoppedAt }
    : awaitingSummary(session, { ...started, stoppedAt });
}

/** Whether the reader of the reading session is asked for unknown words. */
function asksWords({ goals = [] }: HeldSession): boolean {
  return goals.includes("vocabulary");
}

function awaitingSummary(
  session: HeldSession,
  stopped: Stopped,
): Exclude<DeviceReadingSession, { readonly kind: "none" }> {
  const { draft, scanned, fineMissing, fineBetweenPhotos, words, wordsLeftOut, wordsDone } = session;
  return {
    kind: "awaitingSummary",
    ...stopped,
    draft,
    scanned,
    ...(fineMissing === undefined ? {} : { fineMissing }),
    ...(fineBetweenPhotos === undefined ? {} : { fineBetweenPhotos }),
    ...(asksWords(session) ? { asksWords: true as const } : {}),
    ...(words === undefined ? {} : { words }),
    ...(wordsLeftOut === undefined ? {} : { wordsLeftOut }),
    ...(wordsDone === true ? { wordsDone: true as const } : {}),
  };
}

const NO_READING_SESSION: DeviceReadingSession = { kind: "none" };

/**
 * The reading session that the screens show. One that is not handed in comes
 * before one that the reader has left, so none stays behind unseen. One that
 * the reader set aside shows only on the screen of unfinished reading sessions.
 */
export function readingSessionOf({ shownId, sessions }: DeviceRecord): DeviceReadingSession {
  const views = sessions
    .filter((session) => !session.setAside)
    .map(asShown)
    .filter((view) => view !== null);
  const shown = views.find((view) => view.id === shownId) ?? NO_READING_SESSION;
  const isDone = shown.kind === "none" || (shown.kind === "submitted" && shown.left);
  const open = isDone ? views.findLast((view) => view.kind !== "submitted") : undefined;
  return open ?? shown;
}

/** One reading session at a time: the next one starts after the summary is submitted or the reader set it aside. */
export function canStart(session: DeviceReadingSession): boolean {
  return session.kind === "none" || session.kind === "submitted";
}

function changeSession(
  record: DeviceRecord,
  id: string,
  change: (session: HeldSession) => HeldSession,
): DeviceRecord {
  const sessions = record.sessions.map((session) => (session.id === id ? change(session) : session));
  const isChanged = sessions.some((session, index) => session !== record.sessions[index]);
  return isChanged ? { ...record, sessions } : record;
}

export function startReading(
  record: DeviceRecord,
  readingSessionId: string,
  bookId: string,
  now: number,
  goals: readonly Skill[] = [],
): DeviceRecord {
  if (!canStart(readingSessionOf(record))) {
    return record;
  }
  const session: HeldSession = {
    id: readingSessionId,
    bookId,
    startedAt: moment(now),
    stoppedAt: null,
    ...goalsOf(goals),
    draft: "",
    scanned: false,
    summary: null,
    left: false,
    setAside: false,
    confirmed: "none",
    stopPassed: false,
    refusal: null,
  };
  return { ...record, shownId: readingSessionId, sessions: [...record.sessions, session] };
}

/** The goals of a reading session as it holds them: the known skills, and no property without one. */
function goalsOf(values: unknown): { readonly goals?: readonly Skill[] } {
  const goals = Array.isArray(values) ? skillsOf(values) : [];
  return goals.length === 0 ? {} : { goals };
}

/** Whether the reader can go on with the reading session: it has no summary, and no refusal that is final. */
function isUnfinished(session: HeldSession): boolean {
  return session.summary === null && session.refusal?.final !== true && asShown(session) !== null;
}

/** The unfinished reading sessions of the device, in the order in which it holds them. */
export function unfinishedOf({ sessions }: DeviceRecord): readonly HeldSession[] {
  return sessions.filter(isUnfinished);
}

/** Whether a refusal asks for another text. Once the summary is the draft again, that is all it asks. */
function asksForEdit({ step, code }: Refusal): boolean {
  return step === "summary" && recoveryOf("submitSummary", code) === "edit";
}

/** The reader finishes the stopped reading session later. All that the device holds of it stays. */
export function setAside(record: DeviceRecord): DeviceRecord {
  const shown = readingSessionOf(record);
  return shown.kind === "awaitingSummary" || shown.kind === "paused"
    ? changeSession({ ...record, shownId: null }, shown.id, (session) => ({
        ...session,
        setAside: true,
        // The refused text is a draft, so the reading session is unfinished like any other.
        refusal: session.refusal !== null && asksForEdit(session.refusal) ? null : session.refusal,
      }))
    : record;
}

/** The reader goes on with an unfinished reading session of the device, unless another one is open. */
export function resume(record: DeviceRecord, id: string): DeviceRecord {
  const isHeld = unfinishedOf(record).some((session) => session.id === id);
  return isHeld && canStart(readingSessionOf(record))
    ? changeSession({ ...record, shownId: id }, id, (session) => ({ ...session, setAside: false }))
    : record;
}

/** The reader goes on with an unfinished reading session that the core server holds: the device takes it over. */
export function adopt(record: DeviceRecord, recorded: UnfinishedReadingSession): DeviceRecord {
  const { id, bookId, startedAt } = recorded;
  const intervals = recorded.intervals ?? [
    { startedAt, ...(recorded.stoppedAt === undefined ? {} : { stoppedAt: recorded.stoppedAt }) },
  ];
  const stoppedAt = intervals.at(-1)?.stoppedAt ?? null;
  const pauses = pausesOf(intervals);
  const hasEnded = stoppedAt !== null || pauses.length > 0;
  if (record.sessions.some((session) => session.id === id)) {
    return resume(record, id);
  }
  if (record.discards.includes(id) || !canStart(readingSessionOf(record))) {
    return record;
  }
  const session: HeldSession = {
    id,
    bookId,
    startedAt,
    stoppedAt,
    ...goalsOf(recorded.goals),
    draft: "",
    scanned: false,
    summary: null,
    left: false,
    setAside: false,
    confirmed: hasEnded ? "stop" : "start",
    stopPassed: false,
    refusal: null,
  };
  const held = pauses.length === 0 ? session : allConfirmed({ ...session, pauses });
  return { ...record, shownId: id, sessions: [...record.sessions, held] };
}

/** When the timer of a running reading session started last. */
function lastStartOf({ startedAt, pauses }: Pick<Started, "startedAt" | "pauses">): string {
  return pauses?.at(-1)?.resumedAt ?? startedAt;
}

function intervalCountOf(session: DeviceReadingSession): number {
  return session.kind === "none" ? 0 : (session.pauses?.length ?? 0) + 1;
}

/** Whether the reader can pause the running timer. */
export function canPause(session: DeviceReadingSession): boolean {
  return session.kind === "reading" && intervalCountOf(session) < MOST_INTERVALS;
}

/** Whether the reader can read on in the reading session, whose timer stands. */
export function canReadOn(session: DeviceReadingSession): boolean {
  return (
    (session.kind === "paused" || session.kind === "awaitingSummary") && intervalCountOf(session) < MOST_INTERVALS
  );
}

export function pauseReading(record: DeviceRecord, now: number): DeviceRecord {
  const shown = readingSessionOf(record);
  if (shown.kind !== "reading" || !canPause(shown)) {
    return record;
  }
  const stoppedAt = momentNotBefore(lastStartOf(shown), now);
  return changeSession(record, shown.id, (session) => ({ ...session, stoppedAt, paused: true }));
}

/** The session without the mark of the paused reading screen. */
function unpaused(session: HeldSession): HeldSession {
  const rest: Mutable<HeldSession> = { ...session };
  delete rest.paused;
  return rest;
}

/**
 * The reader reads on in the shown reading session, if it is this one: the timer runs at once. Photos, draft
 * and words stay, and the next stop leads to the photos again (DEVICE-024).
 */
export function readOn(record: DeviceRecord, id: string, now: number): DeviceRecord {
  const shown = readingSessionOf(record);
  if (shown.kind === "none" || shown.id !== id || !canReadOn(shown)) {
    return record;
  }
  return changeSession(record, id, (session) => {
    const { stoppedAt, refusal } = session;
    if (stoppedAt === null) {
      return session;
    }
    const rest: Mutable<HeldSession> = { ...unpaused(session) };
    delete rest.wordsDone;
    return {
      ...rest,
      stoppedAt: null,
      pauses: [...(session.pauses ?? []), { stoppedAt, resumedAt: momentNotBefore(stoppedAt, now) }],
      scanned: false,
      // The refused text is a draft again, and that is all the refusal asked.
      refusal: refusal !== null && asksForEdit(refusal) ? null : refusal,
    };
  });
}

export function stopReading(record: DeviceRecord, now: number): DeviceRecord {
  const shown = readingSessionOf(record);
  if (shown.kind === "paused") {
    return changeSession(record, shown.id, unpaused);
  }
  if (shown.kind !== "reading") {
    return record;
  }
  const stoppedAt = momentNotBefore(lastStartOf(shown), now);
  return changeSession(record, shown.id, (session) => ({ ...session, stoppedAt }));
}

/** Whether the reader is done with photographing the pages: they go on to the summary, or back. */
export function markScanned(record: DeviceRecord, scanned: boolean): DeviceRecord {
  const shown = readingSessionOf(record);
  if (shown.kind !== "awaitingSummary" || shown.scanned === scanned) {
    return record;
  }
  return changeSession(record, shown.id, (session) => ({ ...session, scanned }));
}

/** The choice of words of a reading session, with a property only for a list that holds something. */
function withChoice(session: HeldSession, { words, leftOut }: Choice): HeldSession {
  const rest: Mutable<HeldSession> = { ...session };
  delete rest.words;
  delete rest.wordsLeftOut;
  return {
    ...rest,
    ...(words.length === 0 ? {} : { words }),
    ...(leftOut.length === 0 ? {} : { wordsLeftOut: leftOut }),
  };
}

/** The reader selects or deselects unknown words, while they are not done with them. */
export function changeWords(record: DeviceRecord, change: (choice: Choice) => Choice): DeviceRecord {
  const shown = readingSessionOf(record);
  if (shown.kind !== "awaitingSummary" || shown.asksWords !== true) {
    return record;
  }
  return changeSession(record, shown.id, (session) => {
    const before = { words: session.words ?? [], leftOut: session.wordsLeftOut ?? [] };
    const after = change(before);
    return after === before ? session : withChoice(session, after);
  });
}

/** Whether the reader is done with naming words: they go on to the hand-in, or back. */
export function markWordsDone(record: DeviceRecord, done: boolean): DeviceRecord {
  const shown = readingSessionOf(record);
  if (shown.kind !== "awaitingSummary" || (shown.wordsDone === true) === done) {
    return record;
  }
  return changeSession(record, shown.id, (session) => ({ ...session, wordsDone: done }));
}

/** The reader says that these missing pages are fine: they are not told of them again. */
export function acceptMissing(record: DeviceRecord, places: readonly MissingPlace[]): DeviceRecord {
  const shown = readingSessionOf(record);
  if (shown.kind !== "awaitingSummary") {
    return record;
  }
  const between = places.filter(isBetweenPhotos);
  const numbered = places.filter(isBetweenNumbers);
  return changeSession(record, shown.id, (session) => ({
    ...session,
    ...(numbered.length === 0 ? {} : { fineMissing: [...(session.fineMissing ?? []), ...numbered] }),
    ...(between.length === 0 ? {} : { fineBetweenPhotos: [...(session.fineBetweenPhotos ?? []), ...between] }),
  }));
}

/** The reader read a book to the end. */
export function finishBook(record: DeviceRecord, bookId: string, now: number): DeviceRecord {
  return { ...record, finishes: [...record.finishes, { bookId, finishedAt: moment(now), refusal: null }] };
}

// The core server refuses a text with this character, which no reader can see or type.
const NULL_CHARACTER = "\u0000";

export function acceptedText(text: string): string {
  return text.replaceAll(NULL_CHARACTER, "");
}

/** Whether the shown reading session is one whose skipped summary the reader can still write. */
function isSkippedShown(shown: DeviceReadingSession): shown is Extract<DeviceReadingSession, { kind: "submitted" }> {
  return shown.kind === "submitted" && shown.draft !== undefined;
}

export function changeDraft(record: DeviceRecord, text: string): DeviceRecord {
  const shown = readingSessionOf(record);
  if (shown.kind !== "awaitingSummary" && !isSkippedShown(shown)) {
    return record;
  }
  const draft = acceptedText(text);
  return changeSession(record, shown.id, (session) => ({ ...session, draft }));
}

/**
 * Hand in the draft. A draft that is too long stays the draft, and so does a
 * blank one, unless the summary may be left out.
 */
export function submitSummary(record: DeviceRecord, now: number, mayBeBlank = false): DeviceRecord {
  const shown = readingSessionOf(record);
  if (isSkippedShown(shown)) {
    return canHandIn(shown.draft ?? "", false) ? addSummary(record, shown, now) : record;
  }
  if (shown.kind !== "awaitingSummary" || !canHandIn(shown.draft, mayBeBlank)) {
    return record;
  }
  const text = shown.draft.trim() === "" ? "" : shown.draft;
  return handIn(record, shown.id, { text, writtenAt: momentNotBefore(shown.stoppedAt, now) }, (session) => ({
    ...session,
    draft: "",
  }));
}

/** The reader goes on without the summary that is asked: the draft stays, and they can still write it. */
export function skipSummary(record: DeviceRecord, now: number): DeviceRecord {
  const shown = readingSessionOf(record);
  if (shown.kind !== "awaitingSummary") {
    return record;
  }
  const summary = { text: "", writtenAt: momentNotBefore(shown.stoppedAt, now) };
  return handIn(record, shown.id, summary, (session) => ({ ...session, skipped: true }));
}

function handIn(
  record: DeviceRecord,
  id: string,
  summary: NonNullable<HeldSession["summary"]>,
  change: (session: HeldSession) => HeldSession,
): DeviceRecord {
  return changeSession({ ...record, shownId: id }, id, (session) => ({
    ...change(session),
    summary,
    left: false,
    // A refusal of the earlier text says nothing of this one.
    refusal: session.refusal?.step === "summary" ? null : session.refusal,
  }));
}

/** The session without the mark of a skipped summary, and without what was typed for it. */
function unmarked(session: HeldSession): HeldSession {
  const rest: Mutable<HeldSession> = { ...session, draft: "" };
  delete rest.skipped;
  return rest;
}

/** A summary that follows a skip takes the place of the hand-in without one, and is sent. */
function addSummary(
  record: DeviceRecord,
  shown: Extract<DeviceReadingSession, { kind: "submitted" }>,
  now: number,
): DeviceRecord {
  const summary = { text: shown.draft ?? "", writtenAt: momentNotBefore(shown.stoppedAt, now) };
  return handIn(record, shown.id, summary, (session) => ({
    ...unmarked(session),
    confirmed: session.confirmed === "summary" ? "stop" : session.confirmed,
  }));
}

/** Show a reading session with a skipped summary, unless another reading session is open. */
export function openSkipped(record: DeviceRecord, id: string): DeviceRecord {
  const isMarked = record.sessions.some((session) => session.id === id && session.skipped === true);
  if (!isMarked || record.shownId === id || !canStart(readingSessionOf(record))) {
    return record;
  }
  return changeSession({ ...record, shownId: id }, id, (session) =>
    session.setAside ? { ...session, setAside: false } : session,
  );
}

/** An answer of a question is known from elsewhere: the skip ends, unless the device holds typed text. */
export function endSkip(record: DeviceRecord, id: string): DeviceRecord {
  return changeSession(record, id, (session) =>
    session.skipped === true && session.draft.trim() === "" ? unmarked(session) : session,
  );
}

/**
 * The reader is done with the submitted reading session and left its screen.
 * The device records it, so a reload does not show the screen again.
 */
export function leaveSubmitted(record: DeviceRecord): DeviceRecord {
  const shown = readingSessionOf(record);
  if (shown.kind !== "submitted" || shown.left) {
    return record;
  }
  return changeSession(record, shown.id, (session) => ({ ...session, left: true }));
}

/** The reading intervals that the device holds of the reading session. */
function heldIntervals({ startedAt, stoppedAt, pauses }: HeldSession): readonly ReadingInterval[] {
  return startedAt === null
    ? []
    : intervalsOf({ startedAt, stoppedAt, ...(pauses === undefined ? {} : { pauses }) });
}

/** Each start and each stop of these intervals. */
function momentsOf(intervals: readonly ReadingInterval[]): number {
  return intervals.reduce((count, { stoppedAt }) => count + (stoppedAt === undefined ? 1 : 2), 0);
}

const MOMENTS_OF_A_STEP: Readonly<Record<Confirmed, number>> = { none: 0, start: 1, stop: 2, summary: 2 };

/** How many moments of the timer the core server confirmed. */
export function confirmedMomentsOf(session: HeldSession): number {
  return session.confirmed === "summary"
    ? momentsOf(heldIntervals(session))
    : (session.confirmedMoments ?? MOMENTS_OF_A_STEP[session.confirmed]);
}

/** The session with every moment of its timer confirmed. */
function allConfirmed(session: HeldSession): HeldSession {
  return session.pauses === undefined
    ? session
    : { ...session, confirmedMoments: momentsOf(heldIntervals(session)) };
}

/** Whether a reading interval of the reading session has ended: the core server can be told of it. */
function hasEndedInterval({ stoppedAt, pauses }: HeldSession): boolean {
  return stoppedAt !== null || pauses !== undefined;
}

/**
 * Whether an answer of the core server lacks reading time that it had confirmed (DEVICE-006). A running
 * reading interval is never judged.
 */
export function lacksTime(
  held: HeldSession,
  recorded: Pick<RecordedReadingSession, "stoppedAt" | "intervals">,
): boolean {
  const ended =
    recorded.intervals?.filter(({ stoppedAt }) => stoppedAt !== undefined) ??
    (recorded.stoppedAt === undefined || held.startedAt === null
      ? []
      : [{ startedAt: held.startedAt, stoppedAt: recorded.stoppedAt }]);
  if (held.pauses === undefined) {
    // A stop at another moment is no loss: the core server refuses a second stop.
    const isConfirmed = held.stoppedAt !== null && rankOf(held.confirmed) >= rankOf("stop");
    return isConfirmed && ended.length === 0 && recorded.stoppedAt === undefined;
  }
  const confirmed = confirmedMomentsOf(held);
  // An interval that the union with another list made longer still holds the one of the device.
  return heldIntervals(held).some(
    ({ startedAt, stoppedAt }, nth) =>
      stoppedAt !== undefined &&
      confirmed >= 2 * nth + 2 &&
      !ended.some(
        (other) =>
          Date.parse(other.startedAt) <= Date.parse(startedAt) &&
          Date.parse(other.stoppedAt ?? other.startedAt) >= Date.parse(stoppedAt),
      ),
  );
}

/** What of a reading session is still to send, in order. Nothing while the reader decides on a refusal. */
export function writesOf(session: HeldSession): readonly PendingWrite[] {
  const { id, bookId, startedAt, stoppedAt, summary, confirmed, refusal, pauses } = session;
  if (refusal?.final === true) {
    return [];
  }
  const rank = rankOf(confirmed);
  const writes: PendingWrite[] = [];
  if (rank < rankOf("start") && bookId !== null && startedAt !== null) {
    writes.push({ kind: "start", readingSessionId: id, bookId, startedAt, ...goalsOf(session.goals) });
  }
  const intervals = pauses === undefined ? undefined : heldIntervals(session);
  if (intervals === undefined) {
    if (rank < rankOf("stop") && stoppedAt !== null) {
      writes.push({ kind: "stop", readingSessionId: id, stoppedAt });
    }
  } else if (confirmedMomentsOf(session) < momentsOf(intervals)) {
    writes.push({ kind: "timer", readingSessionId: id, intervals });
  }
  if (rank < rankOf("summary") && summary !== null) {
    // Without a list the core server takes the reader as not asked.
    const unknownWords = asksWords(session) && session.wordsDone === true ? (session.words ?? []) : undefined;
    writes.push({
      kind: "summary",
      readingSessionId: id,
      ...summary,
      ...(intervals === undefined ? {} : { intervals }),
      ...(unknownWords === undefined ? {} : { unknownWords }),
    });
  }
  return writes;
}

/**
 * Whether the core server takes what follows a hand-in: the device handed in, or the core server said that the
 * reading session is past its stop and awaits no summary, so it is completed there.
 */
function isCompletedThere({ summary, refusal, stopPassed }: HeldSession): boolean {
  const awaitsNone = stopPassed && refusal?.code === "reading_session_not_awaiting_summary";
  return summary !== null && (refusal?.final !== true || awaitsNone);
}

/**
 * What of the record is still to send, in the order of the reading sessions.
 * The core server takes the complete pages and the answers after the hand-in,
 * so they wait while the device has none of it to send.
 */
export function pendingWritesOf(record: DeviceRecord): readonly PendingWrite[] {
  const { sessions, finishes, discards, completions, answers, readingTimes } = record;
  const unanswered = finishes.filter(({ refusal }) => refusal === null);
  const notHandedIn = new Set(sessions.filter((session) => !isCompletedThere(session)).map(({ id }) => id));
  const afterHandIn = [
    ...completions.map((completion) => ({ kind: "pagesComplete", ...completion }) as const),
    ...answers.map((answer) => ({ kind: "answer", ...answer }) as const),
    ...readingTimes.map((stated) => ({ kind: "readingTime", ...stated }) as const),
  ];
  return [
    ...discards.map((readingSessionId) => ({ kind: "discard", readingSessionId }) as const),
    ...sessions.flatMap(writesOf),
    ...afterHandIn.filter(({ readingSessionId }) => !notHandedIn.has(readingSessionId)),
    ...unanswered.map(({ bookId, finishedAt }) => ({ kind: "finish", bookId, finishedAt }) as const),
  ];
}

/** The handed-in reading sessions whose pages the device has not yet recorded as complete. */
export function untoldOf({ sessions }: DeviceRecord): readonly string[] {
  return sessions.filter(({ summary, pagesTold }) => summary !== null && pagesTold !== true).map(({ id }) => id);
}

/** Record that the pages of each handed-in reading session without a waiting photo are complete. */
export function completePages(
  record: DeviceRecord,
  withPhotos: ReadonlySet<string>,
  language: LanguageCode,
): DeviceRecord {
  const complete = new Set(untoldOf(record).filter((id) => !withPhotos.has(id)));
  if (complete.size === 0) {
    return record;
  }
  return {
    ...record,
    sessions: record.sessions.map((session) =>
      complete.has(session.id) ? { ...session, pagesTold: true } : session,
    ),
    completions: [...record.completions, ...[...complete].map((readingSessionId) => ({ readingSessionId, language }))],
  };
}

/** The reader answers a question. The first answer of a question stays. */
export function answerQuestion(
  record: DeviceRecord,
  readingSessionId: string,
  questionId: string,
  option: number,
): DeviceRecord {
  const answer = { readingSessionId, questionId, option };
  if (record.answers.some((held) => isSameQuestion(held, answer))) {
    return record;
  }
  // A summary after an answer is no practice, so the first answer ends a skip.
  const ended = changeSession(record, readingSessionId, (session) =>
    session.skipped === true ? unmarked(session) : session,
  );
  return { ...ended, answers: [...ended.answers, answer] };
}

/** The reader states how long they read. A later statement replaces an earlier one. */
export function stateReadingTime(record: DeviceRecord, readingSessionId: string, minutes: number): DeviceRecord {
  const others = record.readingTimes.filter((held) => held.readingSessionId !== readingSessionId);
  return { ...record, readingTimes: [...others, { readingSessionId, minutes }] };
}

type AfterHandIn = Extract<PendingWrite, { readonly kind: "pagesComplete" | "answer" | "readingTime" }>;

function without(record: DeviceRecord, write: AfterHandIn): DeviceRecord {
  switch (write.kind) {
    case "answer":
      return { ...record, answers: record.answers.filter((held) => !isSameQuestion(held, write)) };
    case "readingTime":
      // A time that was stated while this one was sent stays.
      return {
        ...record,
        readingTimes: record.readingTimes.filter(
          (held) => held.readingSessionId !== write.readingSessionId || held.minutes !== write.minutes,
        ),
      };
    case "pagesComplete":
      return {
        ...record,
        completions: record.completions.filter((held) => held.readingSessionId !== write.readingSessionId),
      };
  }
}

/** The core server answered: it took the write, lacks what comes before it, or will never take it. */
function settleAfterHandIn(record: DeviceRecord, write: AfterHandIn, settlement: Settlement): DeviceRecord {
  if (settlement.kind === "confirmed") {
    return without(record, write);
  }
  const recovery = recoveryOf(operationOf[write.kind], settlement.code);
  const isHeld = record.sessions.some((session) => session.id === write.readingSessionId);
  if (isHeld && (recovery === "fromStart" || recovery === "fromStop")) {
    const from = recovery === "fromStart" ? "start" : "stop";
    return sendAgain(record, write.readingSessionId, from, settlement.code);
  }
  return recovery === "wait" ? record : without(record, write);
}

/** What a write belongs to: writes of one lane are sent in order, and lanes do not wait for each other. */
export function laneOf(write: PendingWrite): string {
  return write.kind === "finish" ? `finish ${write.bookId} ${write.finishedAt}` : write.readingSessionId;
}

function isSameWrite(one: PendingWrite, other: PendingWrite): boolean {
  return JSON.stringify(one) === JSON.stringify(other);
}

function refused(session: HeldSession, step: Step, code: RejectionCode, final: boolean): HeldSession {
  return { ...session, refusal: { step, code, final, dismissed: false } };
}

/**
 * Send the facts of a reading session again from this step on: the core
 * server lacks them. A device that lacks them too keeps the rest for the reader.
 */
function sendFrom(session: HeldSession, from: "start" | "stop", step: Step, code: RejectionCode): HeldSession {
  const last: Confirmed = from === "start" ? "none" : "start";
  const confirmed = rankOf(last) < rankOf(session.confirmed) ? last : session.confirmed;
  const again = { ...withoutMoments(session), confirmed, stopPassed: false, refusal: null };
  const lacksStart = session.bookId === null || session.startedAt === null;
  const isLacking = from === "start" ? lacksStart : !hasEndedInterval(session);
  return isLacking ? refused(again, step, code, true) : again;
}

/** The session with no count of its own of the confirmed moments, so `confirmed` alone tells it. */
function withoutMoments(session: HeldSession): HeldSession {
  const rest: Mutable<HeldSession> = { ...session };
  delete rest.confirmedMoments;
  return rest;
}

function withDraftOfSummary(session: HeldSession): HeldSession {
  // The reader repairs the summary: they are not asked for the pages again.
  return session.summary === null
    ? session
    : { ...session, draft: session.summary.text, summary: null, scanned: true, left: false };
}

/** The operation that sends this step of the reading session. */
function operationFor(session: HeldSession, step: Step): SessionOperation {
  if (step === "stop" && session.pauses !== undefined) {
    return operationOf.timer;
  }
  return step === "summary" && session.summary?.text === "" ? "completeWithoutSummary" : operationOf[step];
}

function afterRefusal(session: HeldSession, step: Step, code: RejectionCode, isShown: boolean): HeldSession {
  switch (recoveryOf(operationFor(session, step), code)) {
    case "wait":
      return refused(session, step, code, false);
    case "fromStart":
      return sendFrom(session, "start", step, code);
    case "fromStop":
      // The core server is past the stop and refuses the summary all the same: it holds another one.
      return session.stopPassed ? refused(session, step, code, true) : sendFrom(session, "stop", step, code);
    case "edit": {
      const kept = refused(session, step, code, true);
      return isShown ? withDraftOfSummary(kept) : kept;
    }
    case "keep":
      return refused(session, step, code, true);
    case "done":
      return allConfirmed({ ...session, confirmed: step, stopPassed: step === "stop", refusal: null });
  }
}

/** Whether these reading intervals are the first ones that the device holds: it can have recorded more since. */
function isPartOf(carried: readonly ReadingInterval[], held: readonly ReadingInterval[]): boolean {
  return carried.every(({ startedAt, stoppedAt }, nth) => {
    const other = held[nth];
    return other?.startedAt === startedAt && (stoppedAt === undefined || other.stoppedAt === stoppedAt);
  });
}

/**
 * The core server answered a list of reading intervals. It confirms the moments that the list carried, also
 * where the reader has paused or read on since. A refusal of an outdated list says nothing of the next one.
 */
function settleTimer(
  record: DeviceRecord,
  write: Extract<PendingWrite, { readonly kind: "timer" }>,
  settlement: Settlement,
): DeviceRecord {
  const isShown = record.shownId === write.readingSessionId;
  return changeSession(record, write.readingSessionId, (session) => {
    const next = writesOf(session)[0];
    if (next?.kind !== "timer" || !isPartOf(write.intervals, next.intervals)) {
      return session;
    }
    if (settlement.kind === "confirmed") {
      const confirmed: Confirmed = rankOf(session.confirmed) < rankOf("stop") ? "stop" : session.confirmed;
      const confirmedMoments = momentsOf(write.intervals);
      return { ...session, confirmed, confirmedMoments, stopPassed: false, refusal: null };
    }
    return isSameWrite(next, write) ? afterRefusal(session, "stop", settlement.code, isShown) : session;
  });
}

function settleFinish(record: DeviceRecord, write: PendingWrite, settlement: Settlement): DeviceRecord {
  const lane = laneOf(write);
  const isAnswered = (finish: HeldFinish): boolean => laneOf({ kind: "finish", ...finish }) === lane;
  if (!record.finishes.some((finish) => isAnswered(finish) && finish.refusal === null)) {
    return record;
  }
  return {
    ...record,
    finishes:
      settlement.kind === "confirmed"
        ? record.finishes.filter((finish) => !isAnswered(finish))
        : record.finishes.map((finish) => (isAnswered(finish) ? { ...finish, refusal: settlement.code } : finish)),
  };
}

function settleDiscard(record: DeviceRecord, id: string, settlement: Settlement): DeviceRecord {
  const isSettled =
    settlement.kind === "confirmed" || recoveryOf(operationOf.discard, settlement.code) === "done";
  return isSettled && record.discards.includes(id)
    ? { ...record, discards: record.discards.filter((other) => other !== id) }
    : record;
}

/**
 * Take the answer to a write into the record. An answer to a write that is
 * not the next one of its reading session changes nothing: another tab has
 * settled it, or the reader has changed or discarded it.
 */
export function settle(record: DeviceRecord, write: PendingWrite, settlement: Settlement): DeviceRecord {
  if (write.kind === "finish") {
    return settleFinish(record, write, settlement);
  }
  if (write.kind === "discard") {
    return settleDiscard(record, write.readingSessionId, settlement);
  }
  if (write.kind === "pagesComplete" || write.kind === "answer" || write.kind === "readingTime") {
    return settleAfterHandIn(record, write, settlement);
  }
  if (write.kind === "timer") {
    return settleTimer(record, write, settlement);
  }
  const step = write.kind;
  const isShown = record.shownId === write.readingSessionId;
  return changeSession(record, write.readingSessionId, (session) => {
    const next = writesOf(session)[0];
    if (next === undefined || !isSameWrite(next, write)) {
      return session;
    }
    if (settlement.kind !== "confirmed") {
      return afterRefusal(session, step, settlement.code, isShown);
    }
    const answered = { ...session, confirmed: step, refusal: null };
    // The hand-in carried the whole list, so no moment is left to send.
    return step === "summary" ? allConfirmed(answered) : answered;
  });
}

/**
 * The core server lacks facts of a reading session that it had confirmed: send
 * them again. Nothing changes while they are on their way or the reader
 * decides on a refusal.
 */
export function sendAgain(
  record: DeviceRecord,
  id: string,
  from: Step,
  code: RejectionCode,
): DeviceRecord {
  return changeSession(record, id, (session) => {
    if (session.refusal !== null || rankOf(session.confirmed) < rankOf(from)) {
      return session;
    }
    return from === "summary"
      ? { ...session, confirmed: "stop" }
      : sendFrom(session, from, "summary", code);
  });
}

/** Forget the refusal, and send all that the device holds of the reading session. */
export function tryAgain(record: DeviceRecord, id: string): DeviceRecord {
  return changeSession(record, id, (session) => {
    if (session.refusal === null) {
      return session;
    }
    const hasStart = session.bookId !== null && session.startedAt !== null;
    const confirmed: Confirmed = hasStart ? "none" : hasEndedInterval(session) ? "start" : "stop";
    return { ...withoutMoments(session), confirmed, stopPassed: false, refusal: null };
  });
}

/** Whether the reader can repair the refusal by changing the text. */
export function canChangeSummary(session: HeldSession): boolean {
  const { refusal, summary } = session;
  return (
    refusal !== null && summary !== null && asksForEdit(refusal) && asShown(session) !== null
  );
}

/** Show the refused summary of an earlier reading session as the draft, unless another reading session is open. */
export function reopen(record: DeviceRecord, id: string): DeviceRecord {
  const session = record.sessions.find((held) => held.id === id);
  if (session === undefined || !canChangeSummary(session) || !canStart(readingSessionOf(record))) {
    return record;
  }
  return changeSession({ ...record, shownId: id }, id, (held) => ({ ...withDraftOfSummary(held), setAside: false }));
}

/** The device forgets a reading session. The core server is not told. */
export function forget(record: DeviceRecord, id: string): DeviceRecord {
  const sessions = record.sessions.filter((session) => session.id !== id);
  return sessions.length === record.sessions.length
    ? record
    : { ...record, sessions, shownId: record.shownId === id ? null : record.shownId };
}

/** The reader gives up a reading session: the device forgets it, and tells the core server until that has answered. */
export function discardRecorded(record: DeviceRecord, id: string): DeviceRecord {
  return record.discards.includes(id)
    ? record
    : { ...forget(record, id), discards: [...record.discards, id] };
}

/** The reader gives up a reading session of the device. */
export function discard(record: DeviceRecord, id: string): DeviceRecord {
  const held = record.sessions.find((session) => session.id === id);
  if (held === undefined) {
    return record;
  }
  // The core server holds another reading session under this identifier, and that one counts.
  return held.refusal?.code === "reading_session_conflict" ? forget(record, id) : discardRecorded(record, id);
}

/**
 * Whether the core server holds the reading session no longer as unfinished,
 * because it was discarded or handed in on another device.
 */
export function isEnded({ refusal, summary }: HeldSession): boolean {
  if (refusal?.final !== true) {
    return false;
  }
  return (
    refusal.code === "reading_session_discarded" ||
    (refusal.code === "reading_session_not_awaiting_summary" && (summary?.text ?? "") === "")
  );
}

/** The core server answered that a reading session is completed. One without a summary here was handed in elsewhere. */
export function endedElsewhere(record: DeviceRecord, id: string): DeviceRecord {
  return changeSession(record, id, (session) =>
    isUnfinished(session)
      ? allConfirmed({
          ...refused(session, "summary", "reading_session_not_awaiting_summary", true),
          // It has a stop, so it still takes the photos that wait.
          confirmed: "stop",
          stopPassed: true,
        })
      : session,
  );
}

/** Whether a reading session ended elsewhere and the device holds no text of the reader for it. */
function isEndedWithoutText(session: HeldSession): boolean {
  return isEnded(session) && (session.summary?.text ?? "") === "" && session.draft.trim() === "";
}

/**
 * The reading sessions that the device needs no longer, because no photo of
 * them waits: confirmed, not shown and without a skipped summary that the reader
 * can still write, or ended elsewhere without a text here.
 */
export function finishedWith({ sessions, shownId }: DeviceRecord, withPhotos: ReadonlySet<string>): readonly string[] {
  const isDone = ({ confirmed, id, skipped }: HeldSession): boolean =>
    confirmed === "summary" && id !== shownId && skipped !== true;
  return sessions
    .filter((session) => isDone(session) || isEndedWithoutText(session))
    .map(({ id }) => id)
    .filter((id) => !withPhotos.has(id));
}

/** The refusals that the reader is told of. */
export function rejectionsOf({ sessions, finishes }: DeviceRecord): readonly Rejection[] {
  const told = sessions.filter((session) => !isEndedWithoutText(session));
  const ofSessions = told.flatMap(({ id, refusal }) =>
    refusal !== null && refusal.final && !refusal.dismissed
      ? [{ key: `${refusal.step} ${id}`, kind: refusal.step, readingSessionId: id, code: refusal.code }]
      : [],
  );
  const ofFinishes = finishes.flatMap((finish) =>
    finish.refusal === null
      ? []
      : [
          {
            key: laneOf({ kind: "finish", ...finish }),
            kind: "finish" as const,
            readingSessionId: null,
            code: finish.refusal,
          },
        ],
  );
  return [...ofSessions, ...ofFinishes];
}

/** The reader has read the message. The reading session stays; of a finished book nothing is left to keep. */
export function dismiss(record: DeviceRecord, rejection: Rejection): DeviceRecord {
  if (rejection.readingSessionId === null) {
    return {
      ...record,
      finishes: record.finishes.filter((finish) => laneOf({ kind: "finish", ...finish }) !== rejection.key),
    };
  }
  return changeSession(record, rejection.readingSessionId, (session) =>
    session.refusal === null ? session : { ...session, refusal: { ...session.refusal, dismissed: true } },
  );
}

/** Reading time as a derived value of the recorded moments. No timer counts it. */
export function elapsedMilliseconds(session: DeviceReadingSession, now: number): number {
  if (session.kind === "none") {
    return 0;
  }
  return timerMilliseconds(session, session.kind === "reading" ? now : undefined);
}

export function isMoment(value: unknown): value is string {
  return isString(value) && !Number.isNaN(Date.parse(value));
}

function isStep(value: unknown): value is Step {
  return steps.some((step) => step === value);
}

function isConfirmed(value: unknown): value is Confirmed {
  return value === "none" || isStep(value);
}

function isBoolean(value: unknown): value is boolean {
  return typeof value === "boolean";
}

function isMomentOrNull(value: unknown): value is string | null {
  return value === null || isMoment(value);
}

// A refusal with a code that this code does not know, as after a return to an
// earlier build, is forgotten. The write is then sent again and refused anew.
function refusalOf(value: unknown): Refusal | null {
  if (!isRecord(value)) {
    return null;
  }
  const { step, code, final, dismissed } = value;
  return isStep(step) && isRejectionCode(code) && isBoolean(final) && isBoolean(dismissed)
    ? { step, code, final, dismissed }
    : null;
}

function summaryOf(value: unknown): HeldSession["summary"] | undefined {
  if (value === null) {
    return null;
  }
  if (!isRecord(value)) {
    return undefined;
  }
  const { text, writtenAt } = value;
  return isString(text) && isMoment(writtenAt) ? { text, writtenAt } : undefined;
}

function sessionOf(value: unknown): HeldSession | null {
  if (!isRecord(value)) {
    return null;
  }
  const { id, bookId, startedAt, stoppedAt, draft, scanned, left, confirmed, stopPassed } = value;
  // An earlier build of this version stored no mark: the reader could not set a reading session aside.
  const isAside = "setAside" in value ? value["setAside"] : false;
  const summary = summaryOf(value["summary"]);
  // Stored only where the reader called missing pages fine.
  const fineMissing = "fineMissing" in value ? everyItemOf(value["fineMissing"], missingOf) : undefined;
  const fineBetweenPhotos =
    "fineBetweenPhotos" in value ? everyItemOf(value["fineBetweenPhotos"], betweenOf) : undefined;
  const pauses = "pauses" in value ? everyItemOf(value["pauses"], pauseOf) : undefined;
  const paused = "paused" in value ? value["paused"] : undefined;
  const confirmedMoments = "confirmedMoments" in value ? value["confirmedMoments"] : undefined;
  if (
    pauses === null ||
    !(paused === undefined || paused === true) ||
    !(confirmedMoments === undefined || isCount(confirmedMoments)) ||
    fineMissing === null ||
    fineBetweenPhotos === null ||
    !isString(id) ||
    !(bookId === null || isString(bookId)) ||
    !isMomentOrNull(startedAt) ||
    !isMomentOrNull(stoppedAt) ||
    !isString(draft) ||
    !isBoolean(scanned) ||
    !isBoolean(left) ||
    !isBoolean(isAside) ||
    !isConfirmed(confirmed) ||
    !isBoolean(stopPassed) ||
    summary === undefined
  ) {
    return null;
  }
  const refusal = refusalOf(value["refusal"]);
  return {
    id,
    bookId,
    startedAt,
    stoppedAt,
    ...(pauses === undefined ? {} : { pauses }),
    ...(paused === undefined ? {} : { paused }),
    ...(confirmedMoments === undefined ? {} : { confirmedMoments }),
    // Goals that cannot be read are left out: they never cost a reading session.
    ...goalsOf(value["goals"]),
    draft,
    scanned,
    summary,
    left,
    setAside: isAside,
    confirmed,
    stopPassed,
    refusal,
    ...(fineMissing === undefined ? {} : { fineMissing }),
    ...(fineBetweenPhotos === undefined ? {} : { fineBetweenPhotos }),
    ...(value["pagesTold"] === true ? { pagesTold: true } : {}),
    ...(value["skipped"] === true ? { skipped: true } : {}),
    ...wordsOf(value),
  };
}

function pauseOf(value: unknown): Pause | null {
  if (!isRecord(value)) {
    return null;
  }
  const { stoppedAt, resumedAt } = value;
  return isMoment(stoppedAt) && isMoment(resumedAt) ? { stoppedAt, resumedAt } : null;
}

function isCount(value: unknown): value is number {
  return typeof value === "number" && Number.isInteger(value) && value >= 0;
}

function wordOf(value: unknown): NamedWord | null {
  if (!isRecord(value)) {
    return null;
  }
  const { text, way } = value;
  const known = wordWays.find((other) => other === way);
  return isString(text) && known !== undefined ? { text, way: known } : null;
}

/**
 * The words of a stored reading session. A list that cannot be read costs the words and the step, so the
 * reader is asked again, and never the reading session.
 */
function wordsOf(value: Record<string, unknown>): Pick<HeldSession, "words" | "wordsLeftOut" | "wordsDone"> {
  const words = "words" in value ? everyItemOf(value["words"], wordOf) : [];
  const leftOut = "wordsLeftOut" in value ? everyItemOf(value["wordsLeftOut"], discardOf) : [];
  if (words === null || leftOut === null) {
    return {};
  }
  return {
    ...(words.length === 0 ? {} : { words }),
    ...(leftOut.length === 0 ? {} : { wordsLeftOut: leftOut }),
    ...(typeof value["wordsDone"] === "boolean" ? { wordsDone: value["wordsDone"] } : {}),
  };
}

function betweenOf(value: unknown): MissingBetweenPhotos | null {
  if (!isRecord(value)) {
    return null;
  }
  const { afterScanId, beforeScanId } = value;
  return isString(afterScanId) && isString(beforeScanId) ? { afterScanId, beforeScanId } : null;
}

function missingOf(value: unknown): MissingPages | null {
  if (!isRecord(value)) {
    return null;
  }
  const { after, before, count } = value;
  return isNumber(after) && isNumber(before) && isNumber(count) ? { after, before, count } : null;
}

function isNumber(value: unknown): value is number {
  return Number.isInteger(value);
}

function discardOf(value: unknown): string | null {
  return isString(value) ? value : null;
}

function finishOf(value: unknown): HeldFinish | null {
  if (!isRecord(value)) {
    return null;
  }
  const { bookId, finishedAt, refusal } = value;
  return isString(bookId) && isMoment(finishedAt)
    ? { bookId, finishedAt, refusal: isRejectionCode(refusal) ? refusal : null }
    : null;
}

/** Every item of a stored list, or null when one cannot be read: each is a fact. */
export function everyItemOf<Item>(value: unknown, itemOf: (item: unknown) => Item | null): Item[] | null {
  if (!Array.isArray(value)) {
    return null;
  }
  const items = value.map(itemOf).filter((item) => item !== null);
  return items.length === value.length ? items : null;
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

/** When a stored record was changed last. One without the moment counts as the earliest. */
export function changedAtOf(value: unknown): number {
  const changedAt = isRecord(value) ? value["changedAt"] : undefined;
  return typeof changedAt === "number" && Number.isFinite(changedAt) ? changedAt : 0;
}

/** The stored record in stored data, or null when the data is not a record of this account and version. */
export function parseStoredRecord(value: unknown, accountId: string): StoredRecord | null {
  const record = parseRecord(value, accountId);
  return record === null ? null : { record, changedAt: changedAtOf(value) };
}

function parseRecord(value: unknown, accountId: string): DeviceRecord | null {
  if (!isRecord(value) || value["version"] !== RECORD_VERSION || value["accountId"] !== accountId) {
    return null;
  }
  const { shownId } = value;
  const sessions = everyItemOf(value["sessions"], sessionOf);
  const finishes = everyItemOf(value["finishes"], finishOf);
  // An earlier build of this version stored no list.
  const discards = everyItemOf("discards" in value ? value["discards"] : [], discardOf);
  const completions = everyItemOf("completions" in value ? value["completions"] : [], completionOf);
  const answers = everyItemOf("answers" in value ? value["answers"] : [], answerOf);
  if (!(shownId === null || isString(shownId)) || sessions === null || finishes === null) {
    return null;
  }
  const readingTimes = everyItemOf("readingTimes" in value ? value["readingTimes"] : [], readingTimeOf);
  if (discards === null || completions === null || answers === null || readingTimes === null) {
    return null;
  }
  const afterHandIn = { completions, answers, readingTimes };
  return { version: RECORD_VERSION, accountId, shownId, sessions, finishes, discards, ...afterHandIn };
}
