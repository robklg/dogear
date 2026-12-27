// The challenge that the core server answered last, and the met one that the reader opened, as the device
// keeps them for an account (DEVICE-020).
import type { Challenge, ChallengeOfDay, KeyValueStorage, WordQuestion } from "./ports";
import { isRecord, isString } from "./shape";
import { readStored, removeStored, writeStored } from "./stored";

/** Where the browser's storage holds the challenge of an account. */
function challengeKey(accountId: string): string {
  return `dogear.challenge.${accountId}`;
}

function openedKey(accountId: string): string {
  return `dogear.challengeOpened.${accountId}`;
}

type Check = (value: unknown) => boolean;

function optional(check: Check): Check {
  return (value) => value === undefined || check(value);
}

const isNumber: Check = (value) => typeof value === "number";
const isText: Check = isString;
const isTexts: Check = (value) => Array.isArray(value) && value.every(isString);

/** Whether the data is an object whose properties pass their checks. One that no check names is not looked at. */
function has(checks: Readonly<Record<string, Check>>): Check {
  return (value) => isRecord(value) && Object.entries(checks).every(([name, check]) => check(value[name]));
}

const isQuestion = has({
  id: isText,
  text: isText,
  options: isTexts,
  rightOption: isNumber,
  quote: isText,
  askedAgain: (value) => typeof value === "boolean",
  page: optional(isNumber),
  chosenOption: optional(isNumber),
  word: optional(isText),
  explanation: optional(isText),
  bookId: optional(isText),
} satisfies Readonly<Record<keyof WordQuestion, Check>>);

const isChallenge = has({
  id: isText,
  kind: isText,
  state: isText,
  points: isNumber,
  target: isNumber,
  lastDay: isText,
  usual: optional(isNumber),
  progress: optional(isNumber),
  bookId: optional(isText),
  questions: optional((value) => Array.isArray(value) && value.every(isQuestion)),
} satisfies Readonly<Record<keyof Challenge, Check>>);

const isChallengeOfDay = has({ challenge: optional(isChallenge) });

function challengeOf(data: unknown): ChallengeOfDay | null {
  return isChallengeOfDay(data) ? (data as ChallengeOfDay) : null;
}

/** What is kept, or null when the device holds nothing for the account. */
export function storedChallenge(storage: KeyValueStorage, accountId: string): ChallengeOfDay | null {
  return readStored(storage, challengeKey(accountId), "challenge", challengeOf);
}

export function keepChallenge(storage: KeyValueStorage, accountId: string, answer: ChallengeOfDay): void {
  writeStored(storage, challengeKey(accountId), answer);
}

/** The met challenge that the reader opened, or null. */
export function storedOpened(storage: KeyValueStorage, accountId: string): string | null {
  return readStored(storage, openedKey(accountId), "challenge", (data) => (isString(data) ? data : null));
}

export function keepOpened(storage: KeyValueStorage, accountId: string, challengeId: string): void {
  writeStored(storage, openedKey(accountId), challengeId);
}

export function forgetChallenge(storage: KeyValueStorage, accountId: string): void {
  removeStored(storage, challengeKey(accountId));
  removeStored(storage, openedKey(accountId));
}
