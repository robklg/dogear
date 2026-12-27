// The balance and the streak that the core server answered last, as the device
// keeps them for an account, so that a reader sees them without the core server.
// Each has a key of its own, and the balance is a plain number: a copy of the
// app that knows no streak reads it, too.
import type { AccountBalance, KeyValueStorage, Streak } from "./ports";
import { isRecord, isString } from "./shape";
import { readStored, removeStored, writeStored } from "./stored";

/** Where the browser's storage holds the balance of an account. */
function balanceKey(accountId: string): string {
  return `dogear.balance.${accountId}`;
}

function streakKey(accountId: string): string {
  return `dogear.streak.${accountId}`;
}

function pointsOf(data: unknown): number | null {
  return typeof data === "number" && Number.isSafeInteger(data) && data >= 0 ? data : null;
}

/** Whether the text is a day of the calendar, as `YYYY-MM-DD`. */
function isDay(text: string): boolean {
  const moment = Date.parse(`${text}T00:00:00.000Z`);
  return /^\d{4}-\d{2}-\d{2}$/.test(text) && !Number.isNaN(moment) && new Date(moment).toISOString().startsWith(text);
}

function streakOf(data: unknown): Streak | null {
  if (!isRecord(data)) {
    return null;
  }
  const days = data["days"];
  const lastDay = data["lastDay"];
  return typeof days === "number" && Number.isSafeInteger(days) && days >= 1 && isString(lastDay) && isDay(lastDay)
    ? { days, lastDay }
    : null;
}

/** What is kept, or null when the device holds no balance for the account. */
export function storedBalance(storage: KeyValueStorage, accountId: string): AccountBalance | null {
  const points = readStored(storage, balanceKey(accountId), "balance", pointsOf);
  if (points === null) {
    return null;
  }
  const streak = readStored(storage, streakKey(accountId), "streak", streakOf);
  return streak === null ? { points } : { points, streak };
}

export function keepBalance(storage: KeyValueStorage, accountId: string, { points, streak }: AccountBalance): void {
  writeStored(storage, balanceKey(accountId), points);
  if (streak === undefined) {
    removeStored(storage, streakKey(accountId));
  } else {
    writeStored(storage, streakKey(accountId), streak);
  }
}

export function forgetBalance(storage: KeyValueStorage, accountId: string): void {
  removeStored(storage, balanceKey(accountId));
  removeStored(storage, streakKey(accountId));
}
