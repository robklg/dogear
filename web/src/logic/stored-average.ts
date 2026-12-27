// The number of reading sessions of the moving average that an account chose,
// kept on the device (DEVICE-018). A sign-out leaves it.
import { averageChoices, DEFAULT_AVERAGE } from "./averages";
import type { KeyValueStorage } from "./ports";
import { readStored, writeStored } from "./stored";

function keyOf(accountId: string): string {
  return `dogear.averageOver.${accountId}`;
}

/** The choice of the account, and the default without one or with one that is no choice any more. */
export function storedAverage(storage: KeyValueStorage, accountId: string): number {
  const count = readStored(storage, keyOf(accountId), "averageOver", (data) =>
    typeof data === "number" && Number.isInteger(data) && data >= 1 ? data : null,
  );
  return count !== null && averageChoices.includes(count) ? count : DEFAULT_AVERAGE;
}

export function keepAverage(storage: KeyValueStorage, accountId: string, count: number): void {
  writeStored(storage, keyOf(accountId), count);
}
