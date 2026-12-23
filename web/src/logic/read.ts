// A read of the core server: a value per key, such as the books of an account
// or a reading session. A feature that shows a value of the core server reads
// it with `createRead`, so each read repeats an unanswered request with
// backoff, `wake` repeats it at once, the latest answer wins, and another key
// starts again.
import { effect, signal, type ReadonlySignal } from "@preact/signals";

import { createBackoff } from "./backoff";
import type { Answer, RejectionCode, Scheduler } from "./ports";

/** How far the read of the current key has come. */
export type ReadState =
  /** Nothing is asked for: no key, or the read may not send yet. */
  | { readonly kind: "idle" }
  /** Asked for, and not answered yet. */
  | { readonly kind: "loading" }
  | { readonly kind: "loaded" }
  | { readonly kind: "refused"; readonly code: RejectionCode }
  /** The core server left the last request unanswered. A retry waits. */
  | { readonly kind: "unreachable" };

export interface Read<Data> {
  readonly state: ReadonlySignal<ReadState>;
  /** The value that the core server confirmed last for the key, or null. It stays while it is asked for again. */
  readonly value: ReadonlySignal<Data | null>;
  /** Ask now for a value that waits for a retry: when the network returns. Resolves with the request under way. */
  readonly wake: () => Promise<void>;
  /** Ask again: a value asked for before now may lack a change. */
  readonly refresh: () => Promise<void>;
  /** Change the value as this page knows it changed. An answer under way counts for nothing. */
  readonly update: (change: (value: Data | null) => Data) => void;
}

export interface ReadPorts<Key, Data> {
  readonly scheduler: Scheduler;
  /** What to read, or null. Another key drops the value of the one before. */
  readonly key: ReadonlySignal<Key | null>;
  /** Whether the read may send: the core server confirmed the sign-in. The value stays while it may not. */
  readonly maySend: ReadonlySignal<boolean>;
  readonly request: (key: Key) => Promise<Answer<Data>>;
  /** Called when the core server answers a request with "not signed in". */
  readonly onNotSignedIn: () => void;
  /**
   * Whether a value is final. A value that is not final is asked for again,
   * further apart each time: one that the core server completes later. A
   * final value is not asked for again. Without it every value is asked for
   * again when the read may send again.
   */
  readonly isFinal?: (data: Data) => boolean;
  /** Where the device keeps the value of a key. The read starts with the kept value, before and without an answer. */
  readonly kept?: {
    readonly read: (key: Key) => Data | null;
    readonly write: (key: Key, data: Data) => void;
  };
}

const IDLE: ReadState = { kind: "idle" };
const LOADING: ReadState = { kind: "loading" };
const LOADED: ReadState = { kind: "loaded" };
const UNREACHABLE: ReadState = { kind: "unreachable" };

export function createRead<Key, Data>(ports: ReadPorts<Key, Data>): Read<Data> {
  const { key, maySend, request, onNotSignedIn, isFinal, kept } = ports;
  const state = signal<ReadState>(IDLE);
  const value = signal<Data | null>(null);
  const retry = createBackoff(ports.scheduler);
  // The key that the state and the value are about.
  let shownKey: Key | null = null;
  // Whether the value comes from the core server or the device. One that only this
  // page's own changes made is a part of it, and the device keeps no part.
  let isWhole = false;
  // Counts the changes after which an answer under way counts for nothing:
  // another key, a sign-in that changed, a value that this page changed.
  let changes = 0;
  let underWay: Promise<void> | null = null;

  function isSettled(): boolean {
    const known = state.peek();
    const data = value.peek();
    return (
      known.kind === "refused" ||
      (known.kind === "loaded" && isFinal !== undefined && data !== null && isFinal(data))
    );
  }

  function show(data: Data): void {
    value.value = data;
    if (shownKey !== null && isWhole) {
      kept?.write(shownKey, data);
    }
  }

  function apply(answer: Answer<Data>): void {
    switch (answer.kind) {
      case "confirmed":
        isWhole = true;
        show(answer.data);
        state.value = LOADED;
        if (isFinal === undefined || isFinal(answer.data)) {
          retry.reset();
        } else {
          retry.later(() => void load());
        }
        return;
      case "rejected":
        retry.reset();
        state.value = { kind: "refused", code: answer.code };
        return;
      case "notSignedIn":
        retry.reset();
        onNotSignedIn();
        return;
      case "unreachable":
      case "failed":
        state.value = UNREACHABLE;
        retry.later(() => void load());
        return;
    }
  }

  async function ask(asked: Key): Promise<void> {
    const changesBefore = changes;
    const answer = await request(asked);
    underWay = null;
    if (changesBefore !== changes) {
      // Asked before a change: the key of now is asked for, if it may be.
      return load();
    }
    apply(answer);
  }

  // One request at a time.
  async function load(): Promise<void> {
    const current = key.peek();
    if (current === null || !maySend.peek()) {
      return Promise.resolve();
    }
    underWay ??= ask(current);
    return underWay;
  }

  effect(() => {
    const current = key.value;
    const maySendNow = maySend.value;
    changes += 1;
    retry.reset();
    if (current !== shownKey) {
      shownKey = current;
      value.value = current === null ? null : (kept?.read(current) ?? null);
      isWhole = value.peek() !== null;
      state.value = IDLE;
    }
    if (current !== null && maySendNow && !isSettled()) {
      if (state.peek().kind === "idle") {
        state.value = LOADING;
      }
      void load();
    }
  });

  return {
    state,
    value,
    wake: async () => {
      retry.now();
      return underWay ?? Promise.resolve();
    },
    refresh: async () => {
      changes += 1;
      return load();
    },
    update: (change) => {
      changes += 1;
      show(change(value.peek()));
    },
  };
}
