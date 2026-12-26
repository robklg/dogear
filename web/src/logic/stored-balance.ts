// The balance that the core server answered last, as the device keeps it for an
// account, so that a reader sees it without the core server.
import type { KeyValueStorage } from "./ports";
import { readStored, removeStored, writeStored } from "./stored";

/** Where the browser's storage holds the balance of an account. */
function balanceKey(accountId: string): string {
  return `dogear.balance.${accountId}`;
}

function balanceOf(data: unknown): number | null {
  return typeof data === "number" && Number.isSafeInteger(data) && data >= 0 ? data : null;
}

/** The kept balance, or null when the device holds none for the account. */
export function storedBalance(storage: KeyValueStorage, accountId: string): number | null {
  return readStored(storage, balanceKey(accountId), "balance", balanceOf);
}

export function keepBalance(storage: KeyValueStorage, accountId: string, balance: number): void {
  writeStored(storage, balanceKey(accountId), balance);
}

export function forgetBalance(storage: KeyValueStorage, accountId: string): void {
  removeStored(storage, balanceKey(accountId));
}
