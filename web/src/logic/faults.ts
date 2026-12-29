// The faults that the app met in this page: a defect, data outside its
// contract, a storage that refuses. Any module reports one here.
// src/start.tsx records each fault, and the notices tell the person.
import { computed, signal, type ReadonlySignal } from "@preact/signals";

import type { MessageKey } from "../messages";
import type { Operation } from "./ports";
import { isRecord, isString } from "./shape";

/**
 * What the app records of a fault. It names no person: it has no field for
 * the message of an error or for data (FAULT-002).
 */
export type Fault =
  /** The core server answered an operation with a status or data that the HTTP contract does not describe. */
  | { readonly kind: "outsideContract"; readonly operation: Operation; readonly status: number }
  /** The browser's storage holds a value that this code cannot read. */
  | { readonly kind: "unreadableStoredValue"; readonly value: StoredValueName }
  /** The browser's storage refused a call. `error` is the name of what it threw. */
  | {
      readonly kind: "storageRefused";
      readonly action: "read" | "write" | "remove";
      readonly error: string;
    }
  /** An error that no code handled. `frames` are the places in the code, as address:line:column. */
  | { readonly kind: "uncaught"; readonly error: string; readonly frames: readonly string[] };

/** The values that the app keeps in the browser's storage. */
export type StoredValueName = "account" | "books" | "readingSession" | "currentBook" | "searchLanguage" | "bookSearch" | "pagePhoto" | "bookmarks" | "retellings" | "finishedBooks" | "balance" | "streak" | "averageOver" | "challenge" | "themes" | "chosenReader" | "chosenReaderBook" | "chosenReaderSession";

const MOST_FAULTS = 20;
// The place of a frame of a stack, in the notation of each browser engine.
const FRAME_PLACE = /([^\s()@]+:\d+:\d+)\)?$/;

const recorded = signal<readonly Fault[]>([]);

/** The faults of this page, oldest first, each kind of fault once. */
export const faults: ReadonlySignal<readonly Fault[]> = recorded;

export function reportFault(fault: Fault): void {
  const known = recorded.peek();
  const key = JSON.stringify(fault);
  if (known.length < MOST_FAULTS && !known.some((other) => JSON.stringify(other) === key)) {
    recorded.value = [...known, fault];
  }
}

/** The faults so far, which the record then forgets: a test asserts the faults it causes. */
export function takeFaults(): readonly Fault[] {
  const taken = recorded.peek();
  recorded.value = [];
  return taken;
}

/** The name of what was thrown, or its type when it has no name. */
export function errorName(error: unknown): string {
  const name = isRecord(error) ? error["name"] : undefined;
  return isString(name) ? name : typeof error;
}

function framesOf(error: unknown): readonly string[] {
  const stack = isRecord(error) ? error["stack"] : undefined;
  if (!isString(stack)) {
    return [];
  }
  return stack
    .split("\n")
    .map((line) => FRAME_PLACE.exec(line.trim())?.[1])
    .filter((place) => place !== undefined);
}

/** The fault of an error that no code handled. */
export function faultOf(error: unknown): Fault {
  return { kind: "uncaught", error: errorName(error), frames: framesOf(error) };
}

const faultMessage: Readonly<Record<Fault["kind"], MessageKey>> = {
  outsideContract: "faultDefect",
  unreadableStoredValue: "faultStoredValue",
  storageRefused: "faultStorage",
  uncaught: "faultDefect",
};

// The functions are properties, so a component can pass one on as a handler.
export interface FaultNotices {
  /** What to tell the person about the faults of this page. */
  readonly messages: ReadonlySignal<readonly MessageKey[]>;
  /**
   * Whether a reload is the way on. The stored state survives it (DEVICE-001),
   * unless the storage refused: then a reload loses what it did not take.
   */
  readonly reloadAdvised: ReadonlySignal<boolean>;
  readonly reload: () => void;
}

export function createFaultNotices(reload: () => void): FaultNotices {
  const messages = computed(() => [...new Set(faults.value.map((fault) => faultMessage[fault.kind]))].sort());
  return {
    messages,
    reloadAdvised: computed(
      () => messages.value.includes("faultDefect") && !messages.value.includes("faultStorage"),
    ),
    reload,
  };
}
