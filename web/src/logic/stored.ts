// Values in the browser's storage. Storage can be full, switched off or
// changed by hand, so a read gives unknown data and no call throws.
import type { KeyValueStorage } from "./ports";

/** The stored text, or null when it is absent or the storage cannot be read. */
export function readStoredText(storage: KeyValueStorage, key: string): string | null {
  try {
    return storage.getItem(key);
  } catch {
    return null;
  }
}

/** The value that the text holds as JSON, or null when it holds none. */
export function jsonOf(text: string | null): unknown {
  try {
    const value: unknown = text === null ? null : JSON.parse(text);
    return value;
  } catch {
    return null;
  }
}

export function readStored(storage: KeyValueStorage, key: string): unknown {
  return jsonOf(readStoredText(storage, key));
}

/** Whether the storage took the text. The app goes on with what it holds in memory when it did not. */
export function writeStoredText(storage: KeyValueStorage, key: string, text: string): boolean {
  try {
    storage.setItem(key, text);
    return true;
  } catch {
    return false;
  }
}

export function writeStored(storage: KeyValueStorage, key: string, value: unknown): boolean {
  return writeStoredText(storage, key, JSON.stringify(value));
}

export function removeStored(storage: KeyValueStorage, key: string): void {
  try {
    storage.removeItem(key);
  } catch {
    // The value stays; a reader of it checks what it finds.
  }
}
