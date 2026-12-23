// Values in the browser's storage. Storage can be full, switched off or
// changed by hand. No call throws: a refusal and a value that cannot be read
// are reported as faults, and the caller gets null or false.
import { errorName, faultOf, reportFault, type StoredValueName } from "./faults";
import type { KeyValueStorage } from "./ports";

function readText(storage: KeyValueStorage, key: string): string | null {
  try {
    return storage.getItem(key);
  } catch (error) {
    reportFault({ kind: "storageRefused", action: "read", error: errorName(error) });
    return null;
  }
}

/** Whether the storage took the text. */
function writeText(storage: KeyValueStorage, key: string, text: string): boolean {
  try {
    storage.setItem(key, text);
    return true;
  } catch (error) {
    reportFault({ kind: "storageRefused", action: "write", error: errorName(error) });
    return false;
  }
}

/**
 * What an asynchronous call of the browser's storage gives. A refusal is
 * reported and gives `otherwise`, after `reset` has dropped what the failure
 * may have broken. A call on a connection that the browser closed is first
 * made once more.
 */
export async function attemptStorage<Value>(
  action: "read" | "write" | "remove",
  call: () => Promise<Value>,
  reset: () => void,
  otherwise: Value,
  again = true,
): Promise<Value> {
  try {
    return await call();
  } catch (error) {
    reset();
    if (again && errorName(error) === "InvalidStateError") {
      return attemptStorage(action, call, reset, otherwise, false);
    }
    reportFault({ kind: "storageRefused", action, error: errorName(error) });
    return otherwise;
  }
}

// How a browser refuses what the app works without: it has no such store, a
// private window or a setting forbids it, or it is full.
const EXPECTED_REFUSALS: readonly string[] = [
  "AbortError",
  "InvalidStateError",
  "NetworkError",
  "NotSupportedError",
  "QuotaExceededError",
  "SecurityError",
  "UnknownError",
];

/**
 * What a call gives that makes the app better and that it works without, such
 * as keeping a cover. A refusal gives `otherwise`, and is no fault to tell a
 * person of. Any other error is a defect, apart from the names in `alsoExpected`.
 */
export async function attemptOptional<Value>(
  call: () => Promise<Value>,
  otherwise: Value,
  alsoExpected: readonly string[] = [],
): Promise<Value> {
  try {
    return await call();
  } catch (error) {
    if (![...EXPECTED_REFUSALS, ...alsoExpected].includes(errorName(error))) {
      reportFault(faultOf(error));
    }
    return otherwise;
  }
}

/** The value that the text holds as JSON, or undefined when it holds none. */
function jsonOf(text: string): unknown {
  try {
    const value: unknown = JSON.parse(text);
    return value;
  } catch (error) {
    if (errorName(error) !== "SyntaxError") {
      throw error;
    }
    return undefined;
  }
}

/**
 * The stored value under the key, or null when the storage holds none that
 * `parse` can read. `parse` gives null for data that is not the value.
 */
export function readStored<Value>(
  storage: KeyValueStorage,
  key: string,
  name: StoredValueName,
  parse: (data: unknown) => Value | null,
): Value | null {
  const text = readText(storage, key);
  if (text === null) {
    return null;
  }
  const value = parse(jsonOf(text));
  if (value === null) {
    reportFault({ kind: "unreadableStoredValue", value: name });
    // The next write replaces the value, so its text is kept for code or a
    // person that can read it.
    writeText(storage, asideKey(key), text);
  }
  return value;
}

function asideKey(key: string): string {
  return `${key}.unreadable`;
}

/** Whether the storage holds the value under the key a second time, set aside because it could not be read. */
export function isSetAside(storage: KeyValueStorage, key: string): boolean {
  const text = readText(storage, key);
  return text !== null && text === readText(storage, asideKey(key));
}

/** Whether the storage took the value. The app goes on with what it holds in memory when it did not. */
export function writeStored(storage: KeyValueStorage, key: string, value: unknown): boolean {
  return writeText(storage, key, JSON.stringify(value));
}

export function removeStored(storage: KeyValueStorage, key: string): void {
  try {
    storage.removeItem(key);
  } catch (error) {
    // The value stays; a reader of it checks what it finds.
    reportFault({ kind: "storageRefused", action: "remove", error: errorName(error) });
  }
}
