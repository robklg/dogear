import { computed, signal, type ReadonlySignal } from "@preact/signals";

import type { MessageKey } from "../messages";
import { createBackoff } from "./backoff";
import {
  acceptMissing,
  adopt,
  answerQuestion,
  completePages,
  untoldOf,
  canPause,
  canReadOn,
  canStart,
  changeDraft,
  changeWords,
  markWordsDone,
  discard,
  discardRecorded,
  dismiss,
  elapsedMilliseconds,
  emptyRecord,
  endedElsewhere,
  endSkip,
  openSkipped,
  skipSummary,
  finishBook,
  finishedWith,
  forget,
  isEnded,
  lacksTime,
  laneOf,
  leaveSubmitted,
  markScanned,
  parseStoredRecord,
  pauseReading,
  readOn,
  pendingWritesOf,
  readingSessionOf,
  rejectionsOf,
  reopen,
  sendAgain,
  setAside,
  settle,
  startReading,
  stateReadingTime,
  stopReading,
  storedForm,
  submitSummary,
  tryAgain,
  unfinishedOf,
  type DeviceReadingSession,
  type DeviceRecord,
  type HeldSession,
  type PendingWrite,
  type Rejection,
  type Step,
  type StoredRecord,
} from "./device-record";
import { parseVersion1, withVersion1 } from "./device-record-v1";
import type { LanguageCode } from "./languages";
import type { HeldAnswer, HeldReadingTime } from "./quiz-record";
import type { Skill } from "./skills";
import type {
  Answer,
  Clock,
  KeyValueStorage,
  MissingPlace,
  ReadingSessionWrites,
  RecordedReadingSession,
  Scheduler,
  UnfinishedReadingSession,
  UuidSource,
} from "./ports";
import { isSetAside, readStored, removeStored, writeStored } from "./stored";
import type { Choice } from "./unknown-words";

/** The account whose record the device shows, and whether the core server confirmed its sign-in. */
export interface Owner {
  readonly accountId: string;
  /** Writes leave the device only under a sign-in that the core server confirmed. */
  readonly maySend: boolean;
}

/** Why a write stays on the device: the core server gave no answer, or it cannot save the write now. */
export type WaitingCause = "unreachable" | "failed";

// The functions are properties, so a component can pass one on as a handler.
export interface Reading {
  /** The account whose record the device shows, or null. It changes together with `session`. */
  readonly accountId: ReadonlySignal<string | null>;
  /** The reading session of the account that the device shows. */
  readonly session: ReadonlySignal<DeviceReadingSession>;
  /** Every reading session that the device holds, in the order in which they started. */
  readonly sessions: ReadonlySignal<readonly HeldSession[]>;
  /** Those of them that the reader can go on with. */
  readonly unfinished: ReadonlySignal<readonly HeldSession[]>;
  /** The reading sessions that the reader discarded, until the core server has answered. */
  readonly discards: ReadonlySignal<readonly string[]>;
  /** The reading sessions that the reader will finish later. */
  readonly aside: ReadonlySignal<ReadonlySet<string>>;
  /** Reading time of the session, from its stored moments and the clock as `tick` last read it. */
  readonly elapsedMilliseconds: ReadonlySignal<number>;
  readonly canStart: ReadonlySignal<boolean>;
  /** The writes that the core server has not answered, by reading session and in order. */
  readonly pendingWrites: ReadonlySignal<readonly PendingWrite[]>;
  /**
   * The pending writes that stay on the device for now: the last attempt to
   * send one of the same reading session failed, or the core server has not
   * confirmed the sign-in.
   */
  readonly waitingWrites: ReadonlySignal<readonly PendingWrite[]>;
  /** Why the last attempt to send a write failed, by the reading session or the finished book of the write. */
  readonly waitingCauses: ReadonlySignal<ReadonlyMap<string, WaitingCause>>;
  /** The reading sessions of which the core server has not confirmed the stop. It takes no photos of them. */
  readonly unstopped: ReadonlySignal<ReadonlySet<string>>;
  /** The refusals of the core server, until a reader dismisses them. */
  readonly rejections: ReadonlySignal<readonly Rejection[]>;
  readonly start: (bookId: string) => void;
  /** Discard these reading sessions, of this device or of another, and start a new one. The reader confirmed it. */
  readonly startInstead: (readingSessionIds: readonly string[], bookId: string) => void;
  /** Finish the stopped reading session later. All of it stays on the device. */
  readonly setAside: () => void;
  /** Go on with an unfinished reading session, of this device or as the core server holds it. */
  readonly goOn: (session: UnfinishedReadingSession) => void;
  readonly stop: () => void;
  /** Whether the timer of the shown reading session can be paused, and can run again (SCREEN-092). */
  readonly canPause: ReadonlySignal<boolean>;
  readonly canReadOn: ReadonlySignal<boolean>;
  readonly pause: () => void;
  readonly readOn: () => void;
  /** Go on with an unfinished reading session with its timer running. */
  readonly readOnIn: (session: UnfinishedReadingSession) => void;
  readonly changeDraft: (text: string) => void;
  readonly submit: () => void;
  /** Go on without the summary that is asked (SCREEN-106). The reader can still write it. */
  readonly skipSummary: () => void;
  /** Show a reading session with a skipped summary, unless another one is open. */
  readonly openSkipped: (readingSessionId: string) => void;
  /**
   * The reading sessions with a skipped summary of which a question has its answer from elsewhere, while the device
   * still holds typed text: the way back stays, and a hand-in will be refused.
   */
  readonly answeredElsewhere: ReadonlySignal<ReadonlySet<string>>;
  /** The reader left the summary screen: end the way back where the answer is elsewhere and no text is left. */
  readonly leftSkipped: (readingSessionId: string) => void;
  /** The reader goes on from the photos of the pages to the summary, or back to them. */
  readonly markScanned: (scanned: boolean) => void;
  /** The reader says that these missing pages are fine. */
  readonly acceptMissing: (places: readonly MissingPlace[]) => void;
  /** The reader selects or deselects unknown words. */
  readonly changeWords: (change: (choice: Choice) => Choice) => void;
  /** The reader goes on from the unknown words to the hand-in, or back to them. */
  readonly markWordsDone: (done: boolean) => void;
  readonly finishBook: (bookId: string) => void;
  /** The reader is done with the submitted reading session. It sends nothing. */
  readonly leaveSubmitted: () => void;
  readonly dismissRejection: (rejection: Rejection) => void;
  /** Send a refused reading session once more. */
  readonly tryAgain: (readingSessionId: string) => void;
  /** Show a refused summary as the draft again. */
  readonly reopen: (readingSessionId: string) => void;
  /** Forget a reading session, of this device or of another. The reader confirmed it. */
  readonly discard: (readingSessionId: string) => void;
  /**
   * The core server lacks a reading session from this step on: send it again,
   * further apart each time. False: the device does not hold it either.
   */
  readonly sendAgain: (readingSessionId: string, from: Step) => boolean;
  /**
   * Take in a reading session as the core server holds it: send again what it lacks. One that it holds as completed
   * and the device as unfinished was handed in on another device.
   */
  readonly compare: (readingSessionId: string, recorded: RecordedReadingSession) => void;
  /**
   * The reading sessions that are confirmed and not shown, or ended on another device without a text here: the device
   * needs them only for photos that wait.
   */
  readonly finished: ReadonlySignal<readonly string[]>;
  /** Forget the finished reading sessions, apart from those with photos that wait. */
  readonly forgetFinished: (withPhotos: ReadonlySet<string>) => void;
  /** The handed-in reading sessions whose pages are not yet recorded as complete. */
  readonly untold: ReadonlySignal<readonly string[]>;
  /** Tell that the pages are complete of those without a photo that waits, with the app language. */
  readonly completePages: (withPhotos: ReadonlySet<string>, language: LanguageCode) => void;
  /** The answers to questions that the core server has not answered. */
  readonly answered: ReadonlySignal<readonly HeldAnswer[]>;
  readonly answer: (readingSessionId: string, questionId: string, option: number) => void;
  /** The stated reading times that the core server has not answered. */
  readonly unsentTimes: ReadonlySignal<readonly HeldReadingTime[]>;
  /** The minutes of the unanswered ones, by reading session. */
  readonly statedTimes: ReadonlySignal<ReadonlyMap<string, number>>;
  /**
   * The stated time that the core server confirmed last. It is told before the device forgets the write, so
   * that what was read of the core server can take it in first.
   */
  readonly takenTime: ReadonlySignal<HeldReadingTime | null>;
  readonly stateTime: (readingSessionId: string, minutes: number) => void;
  /** That the reading session which the reader was in ended on another device, and the device forgot it. */
  readonly endedNotice: ReadonlySignal<MessageKey | null>;
  readonly clearEnded: () => void;
  /** Read the clock, so that the elapsed reading time follows it. */
  readonly tick: () => void;
  /** Send the pending writes now. Resolves when each is answered or has to wait. */
  readonly flush: () => Promise<void>;
  /** Send the pending writes now, and start again from the first pause: the network returned, or the reader asks. */
  readonly wake: () => Promise<void>;
  /** Take over the record as the storage holds it now. */
  readonly reload: () => void;
}

export interface ReadingPorts {
  readonly writes: ReadingSessionWrites;
  readonly storage: KeyValueStorage;
  readonly clock: Clock;
  readonly scheduler: Scheduler;
  readonly newId: UuidSource;
  readonly owner: ReadonlySignal<Owner | null>;
  /** Called when the core server answers a write with "not signed in". */
  readonly onNotSignedIn: () => void;
  /** Whether the shown reading session asks a summary to hand in. */
  readonly summaryAsked: ReadonlySignal<boolean>;
  /** The goals that the device holds of the account. A reading session keeps those of its start. */
  readonly goals: ReadonlySignal<readonly Skill[]>;
  /** Called before the record drops a reading session that was not handed in, in this tab or in another. */
  readonly onDiscarded: (readingSessionId: string) => void;
}

const NO_READING_SESSION: DeviceReadingSession = { kind: "none" };
const NO_WRITES: readonly PendingWrite[] = [];
const NO_SESSIONS: readonly HeldSession[] = [];
const NO_DISCARDS: readonly string[] = [];

/** Where the browser's storage holds the record of an account. */
export function recordKey(accountId: string): string {
  return `dogear.reading.v2.${accountId}`;
}

/** Where a tab that runs an earlier build holds it. */
export function version1Key(accountId: string): string {
  return `dogear.reading.${accountId}`;
}

/** Discard a reading session of the device, or one that only the core server holds. */
function discardAny(record: DeviceRecord, id: string): DeviceRecord {
  return record.sessions.some((session) => session.id === id) ? discard(record, id) : discardRecorded(record, id);
}

/** Whether a question of any kind has its answer. */
function hasAnswer({ questions = [], inferentialQuestions = [], wordQuestions = [] }: RecordedReadingSession): boolean {
  return [...questions, ...inferentialQuestions, ...wordQuestions].some(({ chosenOption }) => chosenOption !== undefined);
}

function isFact(write: PendingWrite): boolean {
  return ["start", "stop", "timer", "summary", "finish"].includes(write.kind);
}

export function createReading(ports: ReadingPorts): Reading {
  const { writes, storage, clock, newId, owner } = ports;
  const record = signal<DeviceRecord | null>(null);
  const now = signal(clock.now());
  const endedNotice = signal<MessageKey | null>(null);
  const takenTime = signal<HeldReadingTime | null>(null);
  const answeredElsewhere = signal<ReadonlySet<string>>(new Set());
  const retry = createBackoff(ports.scheduler);
  // For what the core server had confirmed and lacks. It grows apart from the
  // retries, so a core server that loses the same thing each time is asked ever less.
  const repair = createBackoff(ports.scheduler);
  // The lanes whose last attempt failed, and why.
  const waiting = signal<ReadonlyMap<string, WaitingCause>>(new Map());
  // The moment of the last change of the record that this tab holds. It is
  // later than the stored one when the storage refused the last change.
  let changedAt = 0;
  let sending: Promise<void> | null = null;
  // The account whose sign-in the core server confirmed, and how often that changed.
  let confirmedAccountId: string | null = null;
  let signIns = 0;

  /** The record as the storage holds it now, or null when it holds none that this code can read. */
  function readRecord(accountId: string): StoredRecord | null {
    return readStored(storage, recordKey(accountId), "readingSession", (data) =>
      parseStoredRecord(data, accountId),
    );
  }

  /** The later of the stored record and the one that this tab holds of the account. */
  function latest(accountId: string): StoredRecord | null {
    const stored = readRecord(accountId);
    const held = record.peek();
    return held?.accountId !== accountId || (stored !== null && stored.changedAt >= changedAt)
      ? stored
      : { record: held, changedAt };
  }

  // The latest record, with what an earlier build stored: that is taken over
  // once, and again when one of its tabs stores more.
  function takeOver(accountId: string): StoredRecord | null {
    const key = version1Key(accountId);
    const version1 = readStored(storage, key, "readingSession", (data) => parseVersion1(data, accountId));
    if (version1 === null) {
      if (isSetAside(storage, key)) {
        removeStored(storage, key);
      }
      return latest(accountId);
    }
    const merged = withVersion1(latest(accountId), version1);
    // A storage that refuses the merged record keeps the earlier one, and this tab works on with both.
    if (writeStored(storage, recordKey(accountId), storedForm(merged))) {
      removeStored(storage, key);
    }
    return merged;
  }

  /** Show the next record of the same account. */
  function show(next: DeviceRecord): void {
    // A reading session leaves the record unconfirmed only when the reader discards it, here or in another tab, or
    // when it ended on another device.
    const discarded = (record.peek()?.sessions ?? []).filter(
      ({ id, confirmed }) => confirmed !== "summary" && !next.sessions.some((session) => session.id === id),
    );
    // Told first: what follows the record would send the photos that waited for the reading session.
    for (const { id } of discarded) {
      ports.onDiscarded(id);
    }
    record.value = next;
  }

  // Another tab may have changed the record since this tab read it, so a
  // change applies to the later of the stored record and the one this tab
  // holds, and is stored before it is shown (DEVICE-001).
  function update(change: (current: DeviceRecord) => DeviceRecord): void {
    const accountId = record.peek()?.accountId;
    const current = accountId === undefined ? null : latest(accountId);
    if (current === null) {
      return;
    }
    const next = change(current.record);
    changedAt = current.changedAt;
    if (next !== current.record) {
      // A change is later than the record it changes, also when the clock of the device was set back.
      changedAt = Math.max(clock.now(), current.changedAt + 1);
      writeStored(storage, recordKey(next.accountId), storedForm({ record: next, changedAt }));
    }
    show(next);
  }

  /** Lower how far a reading session is confirmed, and send the rest after a pause. */
  function repairFrom(id: string, from: Step): void {
    const before = sessionOfLane(id)?.confirmed;
    const code = from === "start" ? "reading_session_unknown" : "reading_session_not_stopped";
    update((current) => sendAgain(current, id, from, code));
    // Each photo of a reading session can tell that it is lacking: the first plans the repair.
    if (sessionOfLane(id)?.confirmed !== before) {
      repair.later(() => void flush());
    }
  }

  async function send(write: PendingWrite): Promise<Answer<unknown>> {
    switch (write.kind) {
      case "start":
        return writes.startReadingSession(write.readingSessionId, {
          bookId: write.bookId,
          startedAt: write.startedAt,
          ...(write.goals === undefined ? {} : { goals: write.goals }),
        });
      case "stop":
        return writes.stopReading(write.readingSessionId, { stoppedAt: write.stoppedAt });
      case "timer":
        return writes.recordTimer(write.readingSessionId, write.intervals);
      case "summary": {
        const lists = {
          ...(write.unknownWords === undefined ? {} : { unknownWords: write.unknownWords }),
          ...(write.intervals === undefined ? {} : { intervals: write.intervals }),
        };
        // An empty text stands for a reading session that is handed in without a summary.
        if (write.text === "") {
          return writes.completeWithoutSummary(write.readingSessionId, { completedAt: write.writtenAt, ...lists });
        }
        return writes.submitSummary(write.readingSessionId, {
          text: write.text,
          writtenAt: write.writtenAt,
          ...lists,
        });
      }
      case "finish":
        return writes.finishBook(write.bookId, { finishedAt: write.finishedAt });
      case "discard":
        return writes.discardReadingSession(write.readingSessionId);
      case "pagesComplete":
        return writes.requestAssessment(write.readingSessionId, { language: write.language });
      case "answer":
        return writes.answerQuestion(write.readingSessionId, write.questionId, { option: write.option });
      case "readingTime":
        return writes.stateReadingTime(write.readingSessionId, { minutes: write.minutes });
    }
  }

  /** The first write of the lanes that this round has not ended. */
  function nextWrite(ended: ReadonlySet<string>): PendingWrite | undefined {
    const held = record.peek();
    return held === null || owner.peek()?.maySend !== true
      ? undefined
      : pendingWritesOf(held).find((write) => !ended.has(laneOf(write)));
  }

  function setWaiting(lane: string, cause: WaitingCause | null): void {
    if ((waiting.peek().get(lane) ?? null) === cause) {
      return;
    }
    const next = new Map(waiting.peek());
    if (cause === null) {
      next.delete(lane);
    } else {
      next.set(lane, cause);
    }
    waiting.value = next;
  }

  function sessionOfLane(lane: string): HeldSession | undefined {
    return record.peek()?.sessions.find(({ id }) => id === lane);
  }

  // One round over all that is to send. One write is in flight at a time, so
  // the core server receives those of a reading session in order. A write that
  // stays unsettled ends the turn of its reading session, not of the others.
  async function sendRound(first: PendingWrite): Promise<void> {
    const ended = new Set<string>();
    const repaired = new Set<string>();
    try {
      for (let next: PendingWrite | undefined = first; next !== undefined; next = nextWrite(ended)) {
        const write = next;
        const lane = laneOf(write);
        const accountId = record.peek()?.accountId;
        const signIn = signIns;
        const answer = await send(write);
        if (record.peek()?.accountId !== accountId) {
          // Another account took over the device. The write stays in the
          // stored record of its account and is sent again under its sign-in.
          continue;
        }
        if (answer.kind === "notSignedIn") {
          if (signIn !== signIns) {
            // The sign-in of the request ended and the account signed in again
            // since. The answer says nothing about the sign-in of now.
            continue;
          }
          ports.onNotSignedIn();
          return;
        }
        if (answer.kind === "unreachable" || answer.kind === "failed") {
          ended.add(lane);
          setWaiting(lane, answer.kind);
          continue;
        }
        if (write.kind === "readingTime" && answer.kind === "confirmed") {
          takenTime.value = { readingSessionId: write.readingSessionId, minutes: write.minutes };
        }
        update((current) => settle(current, write, answer));
        const isRepair = answer.kind === "rejected" && write.kind !== "finish" && isUnsettled(write);
        // The core server refused it for now, or lost the reading session twice in one round.
        const waits = isRepair && (sessionOfLane(lane)?.refusal !== null || repaired.has(lane));
        if (isRepair) {
          repaired.add(lane);
        }
        if (waits) {
          ended.add(lane);
        }
        setWaiting(lane, waits ? "failed" : null);
      }
      if (ended.size > 0) {
        retry.later(() => void flush());
      } else {
        retry.reset();
      }
    } finally {
      sending = null;
    }
  }

  /** Whether the write is still to send after its answer. */
  function isUnsettled(write: PendingWrite): boolean {
    const held = record.peek();
    return (
      held !== null &&
      pendingWritesOf(held).some((other) => laneOf(other) === laneOf(write) && other.kind === write.kind)
    );
  }

  async function flush(): Promise<void> {
    const first = nextWrite(new Set());
    if (sending === null && first !== undefined) {
      // With a write to send, `sendRound` waits for an answer before it ends,
      // so it clears `sending` after this assignment.
      sending = sendRound(first);
    }
    return sending ?? Promise.resolve();
  }

  function tick(): void {
    now.value = clock.now();
  }

  function act(change: (current: DeviceRecord) => DeviceRecord): void {
    tick();
    update(change);
    void flush();
  }

  owner.subscribe((shown) => {
    const confirmed = shown?.maySend === true ? shown.accountId : null;
    if (confirmed !== confirmedAccountId) {
      confirmedAccountId = confirmed;
      signIns += 1;
    }
    if (shown?.accountId !== record.peek()?.accountId) {
      retry.reset();
      repair.reset();
      waiting.value = new Map();
      const stored = shown === null ? null : takeOver(shown.accountId);
      changedAt = stored?.changedAt ?? 0;
      record.value = shown === null ? null : (stored?.record ?? emptyRecord(shown.accountId));
    }
    void flush();
  });

  const session = computed(() =>
    record.value === null ? NO_READING_SESSION : readingSessionOf(record.value),
  );
  const pendingWrites = computed(() => (record.value === null ? NO_WRITES : pendingWritesOf(record.value)));
  const sessions = computed(() => record.value?.sessions ?? NO_SESSIONS);
  // The reader is done with what they discarded, so a discard that waits is not told as unsaved work.
  // Nor is what follows a hand-in: that the pages are complete, and the answers to questions.
  const facts = computed(() => pendingWrites.value.filter(isFact));

  return {
    unfinished: computed(() => (record.value === null ? NO_SESSIONS : unfinishedOf(record.value))),
    discards: computed(() => record.value?.discards ?? NO_DISCARDS),
    aside: computed(() => new Set(sessions.value.flatMap((held) => (held.setAside ? [held.id] : [])))),
    accountId: computed(() => record.value?.accountId ?? null),
    session,
    sessions,
    elapsedMilliseconds: computed(() => elapsedMilliseconds(session.value, now.value)),
    canStart: computed(() => record.value !== null && canStart(session.value)),
    pendingWrites,
    waitingWrites: computed(() =>
      owner.value?.maySend === true
        ? facts.value.filter((write) => waiting.value.has(laneOf(write)))
        : facts.value,
    ),
    waitingCauses: computed(() => {
      const lanes = new Set(facts.value.map(laneOf));
      return new Map([...waiting.value].filter(([lane]) => lanes.has(lane)));
    }),
    unstopped: computed(
      () =>
        new Set(
          sessions.value.flatMap(({ id, confirmed }) => (confirmed === "none" || confirmed === "start" ? [id] : [])),
        ),
    ),
    rejections: computed(() => (record.value === null ? [] : rejectionsOf(record.value))),
    start: (bookId) => {
      act((current) =>
        canStart(readingSessionOf(current))
          ? startReading(current, newId(), bookId, now.peek(), ports.goals.peek())
          : current,
      );
    },
    startInstead: (ids, bookId) => {
      act((current) => {
        // Another tab may have started one: the reader sees it, and nothing is discarded.
        if (!canStart(readingSessionOf(current))) {
          return current;
        }
        return startReading(ids.reduce(discardAny, current), newId(), bookId, now.peek(), ports.goals.peek());
      });
    },
    setAside: () => {
      update(setAside);
    },
    goOn: (unfinished) => {
      tick();
      update((current) => adopt(current, unfinished));
    },
    stop: () => {
      act((current) => stopReading(current, now.peek()));
    },
    canPause: computed(() => canPause(session.value)),
    canReadOn: computed(() => canReadOn(session.value)),
    pause: () => {
      act((current) => pauseReading(current, now.peek()));
    },
    readOn: () => {
      const shown = session.peek();
      if (shown.kind !== "none") {
        act((current) => readOn(current, shown.id, now.peek()));
      }
    },
    readOnIn: (unfinished) => {
      act((current) => readOn(adopt(current, unfinished), unfinished.id, now.peek()));
    },
    changeDraft: (text) => {
      update((current) => changeDraft(current, text));
    },
    submit: () => {
      act((current) => submitSummary(current, now.peek(), !ports.summaryAsked.peek()));
    },
    skipSummary: () => {
      act((current) => skipSummary(current, now.peek()));
    },
    openSkipped: (id) => {
      update((current) => openSkipped(current, id));
    },
    answeredElsewhere,
    leftSkipped: (id) => {
      if (answeredElsewhere.peek().has(id)) {
        update((current) => endSkip(current, id));
      }
    },
    markScanned: (scanned) => {
      update((current) => markScanned(current, scanned));
    },
    acceptMissing: (places) => {
      update((current) => acceptMissing(current, places));
    },
    changeWords: (change) => {
      update((current) => changeWords(current, change));
    },
    markWordsDone: (done) => {
      update((current) => markWordsDone(current, done));
    },
    finishBook: (bookId) => {
      act((current) => finishBook(current, bookId, now.peek()));
    },
    leaveSubmitted: () => {
      update(leaveSubmitted);
    },
    dismissRejection: (rejection) => {
      update((current) => dismiss(current, rejection));
    },
    tryAgain: (id) => {
      act((current) => tryAgain(current, id));
    },
    reopen: (id) => {
      update((current) => reopen(current, id));
    },
    discard: (id) => {
      act((current) => discardAny(current, id));
      setWaiting(id, null);
    },
    sendAgain: (id, from) => {
      if (sessionOfLane(id) === undefined) {
        return false;
      }
      repairFrom(id, from);
      return true;
    },
    compare: (id, recorded) => {
      const { state } = recorded;
      const held = sessionOfLane(id);
      if (held?.refusal !== null) {
        return;
      }
      if (state === "completed") {
        if (held.summary === null) {
          update((current) => endedElsewhere(current, id));
        } else if (held.skipped === true && hasAnswer(recorded)) {
          answeredElsewhere.value = new Set([...answeredElsewhere.peek(), id]);
          update((current) => endSkip(current, id));
        }
        return;
      }
      // The state reading alone lacks nothing: the reader may read on, here or on another device.
      const lacks: Step | null = lacksTime(held, recorded) ? "stop" : held.confirmed === "summary" ? "summary" : null;
      if (lacks !== null) {
        repairFrom(id, lacks);
      }
    },
    finished: computed(() => (record.value === null ? [] : finishedWith(record.value, new Set()))),
    untold: computed(() => (record.value === null ? [] : untoldOf(record.value))),
    completePages: (withPhotos, language) => {
      // Without one that is due, the record is left as it is: a change of it asks again which are due.
      const held = record.peek();
      if (held !== null && completePages(held, withPhotos, language) !== held) {
        act((current) => completePages(current, withPhotos, language));
      }
    },
    answered: computed(() => record.value?.answers ?? []),
    answer: (readingSessionId, questionId, option) => {
      act((current) => answerQuestion(current, readingSessionId, questionId, option));
    },
    unsentTimes: computed(() => record.value?.readingTimes ?? []),
    statedTimes: computed(
      () => new Map((record.value?.readingTimes ?? []).map((time) => [time.readingSessionId, time.minutes])),
    ),
    takenTime,
    stateTime: (readingSessionId, minutes) => {
      act((current) => stateReadingTime(current, readingSessionId, minutes));
    },
    forgetFinished: (withPhotos) => {
      const held = record.peek();
      if (held === null || finishedWith(held, withPhotos).length === 0) {
        return;
      }
      const inIt = held.sessions.some(
        (session) => session.id === held.shownId && isEnded(session) && !withPhotos.has(session.id),
      );
      update((current) => finishedWith(current, withPhotos).reduce(forget, current));
      // One that the reader left for later goes without a word. Of this one they saw the time count.
      if (inIt && record.peek()?.shownId !== held.shownId) {
        endedNotice.value = "endedElsewhere";
      }
    },
    endedNotice,
    clearEnded: () => {
      endedNotice.value = null;
    },
    tick,
    flush,
    wake: async () => {
      retry.reset();
      repair.reset();
      return flush();
    },
    reload: () => {
      const accountId = record.peek()?.accountId;
      const taken = accountId === undefined ? null : takeOver(accountId);
      if (taken !== null) {
        changedAt = taken.changedAt;
        show(taken.record);
      }
    },
  };
}
