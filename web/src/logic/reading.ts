import { computed, signal, type ReadonlySignal } from "@preact/signals";

import { createBackoff } from "./backoff";
import {
  canStart,
  changeDraft,
  dismiss,
  elapsedMilliseconds,
  emptyRecord,
  finishBook,
  leaveSubmitted,
  markScanned,
  parseStoredRecord,
  settle,
  startReading,
  stopReading,
  storedForm,
  submitSummary,
  type DeviceReadingSession,
  type DeviceRecord,
  type PendingWrite,
  type Rejection,
  type StoredRecord,
} from "./device-record";
import type { Answer, Clock, KeyValueStorage, ReadingSessionWrites, Scheduler, UuidSource } from "./ports";
import { readStored, writeStored } from "./stored";

/** The account whose record the device shows, and whether the core server confirmed its sign-in. */
export interface Owner {
  readonly accountId: string;
  /** Writes leave the device only under a sign-in that the core server confirmed. */
  readonly maySend: boolean;
}

// The functions are properties, so a component can pass one on as a handler.
export interface Reading {
  /** The account whose record the device shows, or null. It changes together with `session`. */
  readonly accountId: ReadonlySignal<string | null>;
  /** The reading session of the account that the device shows. */
  readonly session: ReadonlySignal<DeviceReadingSession>;
  /** Reading time of the session, from its stored moments and the clock as `tick` last read it. */
  readonly elapsedMilliseconds: ReadonlySignal<number>;
  readonly canStart: ReadonlySignal<boolean>;
  /** The writes that the core server has not answered, oldest first. */
  readonly pendingWrites: ReadonlySignal<readonly PendingWrite[]>;
  /**
   * The pending writes that stay on the device for now: the core server left
   * the last one unanswered, or it has not confirmed the sign-in.
   */
  readonly waitingWrites: ReadonlySignal<readonly PendingWrite[]>;
  /** The writes that the core server rejected, until a reader dismisses them. */
  readonly rejections: ReadonlySignal<readonly Rejection[]>;
  readonly start: (bookId: string) => void;
  readonly stop: () => void;
  readonly changeDraft: (text: string) => void;
  readonly submit: () => void;
  /** The reader goes on from the photos of the pages to the summary, or back to them. */
  readonly markScanned: (scanned: boolean) => void;
  readonly finishBook: (bookId: string) => void;
  /** The reader is done with the submitted reading session. It sends nothing. */
  readonly leaveSubmitted: () => void;
  readonly dismissRejection: (rejection: Rejection) => void;
  /** Read the clock, so that the elapsed reading time follows it. */
  readonly tick: () => void;
  /** Send the pending writes now. Resolves when the outbox is empty or has to wait. */
  readonly flush: () => Promise<void>;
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
}

const NO_READING_SESSION: DeviceReadingSession = { kind: "none" };
const NO_WRITES: readonly PendingWrite[] = [];

/** Where the browser's storage holds the record of an account. */
export function recordKey(accountId: string): string {
  return `dogear.reading.${accountId}`;
}

export function createReading(ports: ReadingPorts): Reading {
  const { writes, storage, clock, newId, owner } = ports;
  const record = signal<DeviceRecord | null>(null);
  const now = signal(clock.now());
  const retry = createBackoff(ports.scheduler);
  // Whether the core server left the last write unanswered.
  const unanswered = signal(false);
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

  // Another tab may have changed the record since this tab read it, so a
  // change applies to the later of the stored record and the one this tab
  // holds, and is stored before it is shown (DEVICE-001).
  function update(change: (current: DeviceRecord) => DeviceRecord): void {
    const held = record.peek();
    if (held === null) {
      return;
    }
    const stored = readRecord(held.accountId);
    const current = stored !== null && stored.changedAt >= changedAt ? stored : { record: held, changedAt };
    const next = change(current.record);
    changedAt = current.changedAt;
    if (next !== current.record) {
      // A change is later than the record it changes, also when the clock of the device was set back.
      changedAt = Math.max(clock.now(), current.changedAt + 1);
      writeStored(storage, recordKey(next.accountId), storedForm({ record: next, changedAt }));
    }
    record.value = next;
  }

  async function send(write: PendingWrite): Promise<Answer<unknown>> {
    switch (write.kind) {
      case "start":
        return writes.startReadingSession(write.readingSessionId, {
          bookId: write.bookId,
          startedAt: write.startedAt,
        });
      case "stop":
        return writes.stopReading(write.readingSessionId, { stoppedAt: write.stoppedAt });
      case "summary":
        return writes.submitSummary(write.readingSessionId, {
          text: write.text,
          writtenAt: write.writtenAt,
        });
      case "finish":
        return writes.finishBook(write.bookId, { finishedAt: write.finishedAt });
    }
  }

  function nextWrite(): PendingWrite | undefined {
    return owner.peek()?.maySend === true ? record.peek()?.outbox[0] : undefined;
  }

  // One write is in flight at a time, so the core server receives them in order.
  async function sendFrom(first: PendingWrite): Promise<void> {
    try {
      for (let next: PendingWrite | undefined = first; next !== undefined; next = nextWrite()) {
        const write = next;
        const accountId = record.peek()?.accountId;
        const signIn = signIns;
        const answer = await send(write);
        if (record.peek()?.accountId !== accountId) {
          // Another account took over the device. The write stays in the
          // stored record of its account and is sent again under its sign-in.
          continue;
        }
        if (answer.kind === "notSignedIn" && signIn !== signIns) {
          // The sign-in of the request ended and the account signed in again
          // since. The answer says nothing about the sign-in of now.
          continue;
        }
        if (answer.kind === "unreachable") {
          unanswered.value = true;
          retry.later(() => void flush());
          return;
        }
        unanswered.value = false;
        retry.reset();
        if (answer.kind === "notSignedIn") {
          ports.onNotSignedIn();
          return;
        }
        update((current) => settle(current, write, answer));
      }
    } finally {
      sending = null;
    }
  }

  async function flush(): Promise<void> {
    const first = nextWrite();
    if (sending === null && first !== undefined) {
      // With a write to send, `sendFrom` waits for an answer before it ends,
      // so it clears `sending` after this assignment.
      sending = sendFrom(first);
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
      unanswered.value = false;
      const stored = shown === null ? null : readRecord(shown.accountId);
      changedAt = stored?.changedAt ?? 0;
      record.value = shown === null ? null : (stored?.record ?? emptyRecord(shown.accountId));
    }
    void flush();
  });

  const session = computed(() => record.value?.readingSession ?? NO_READING_SESSION);
  const pendingWrites = computed(() => record.value?.outbox ?? NO_WRITES);
  const staysOnDevice = computed(() => unanswered.value || owner.value?.maySend !== true);

  return {
    accountId: computed(() => record.value?.accountId ?? null),
    session,
    elapsedMilliseconds: computed(() => elapsedMilliseconds(session.value, now.value)),
    canStart: computed(() => record.value !== null && canStart(session.value)),
    pendingWrites,
    waitingWrites: computed(() => (staysOnDevice.value ? pendingWrites.value : NO_WRITES)),
    rejections: computed(() => record.value?.rejections ?? []),
    start: (bookId) => {
      act((current) =>
        canStart(current.readingSession) ? startReading(current, newId(), bookId, now.peek()) : current,
      );
    },
    stop: () => {
      act((current) => stopReading(current, now.peek()));
    },
    changeDraft: (text) => {
      update((current) => changeDraft(current, text));
    },
    submit: () => {
      act((current) => submitSummary(current, now.peek()));
    },
    markScanned: (scanned) => {
      update((current) => markScanned(current, scanned));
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
    tick,
    flush,
    reload: () => {
      update((current) => current);
    },
  };
}
