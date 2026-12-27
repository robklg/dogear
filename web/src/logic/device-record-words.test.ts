import { expect, test } from "vitest";

import {
  changeDraft,
  changeWords,
  emptyRecord,
  markScanned,
  markWordsDone,
  parseStoredRecord,
  pendingWritesOf,
  readingSessionOf,
  reopen,
  setAside,
  resume,
  settle,
  startReading,
  stopReading,
  storedForm,
  submitSummary,
  type DeviceRecord,
} from "./device-record";
import type { Skill } from "./skills";
import { addTyped, deselectWord } from "./unknown-words";

const account = "00000000-0000-4000-8000-00000000000a";
const book = "00000000-0000-4000-8000-00000000000b";
const id = "00000000-0000-4000-8000-000000000001";
const at = Date.parse("2026-03-14T16:00:00.000Z");

function stopped(goals: readonly Skill[] = ["vocabulary"]): DeviceRecord {
  return markScanned(stopReading(startReading(emptyRecord(account), id, book, at, goals), at + 60_000), true);
}

function withWords(record: DeviceRecord, ...words: string[]): DeviceRecord {
  return changeWords(record, (choice) => words.reduce((held, text) => addTyped(held, text), choice));
}

function handedIn(record: DeviceRecord, summary = "A fox."): DeviceRecord {
  return submitSummary(changeDraft(record, summary), at + 120_000, true);
}

function summaryWrite(record: DeviceRecord) {
  return pendingWritesOf(record).find((write) => write.kind === "summary");
}

function reloaded(record: DeviceRecord): DeviceRecord | undefined {
  const stored = JSON.parse(JSON.stringify(storedForm({ record, changedAt: at }))) as unknown;
  return parseStoredRecord(stored, account)?.record;
}

/** The stored record with another value of one property of its reading session. */
function reloadedWith(record: DeviceRecord, property: string, value: unknown): DeviceRecord | undefined {
  const stored = JSON.parse(JSON.stringify(storedForm({ record, changedAt: at }))) as {
    sessions: Record<string, unknown>[];
  };
  stored.sessions = stored.sessions.map((session) => ({ ...session, [property]: value }));
  return parseStoredRecord(stored, account)?.record;
}

test("DEVICE-019 words, deselected words and the step survive a reload and Finish later", () => {
  const record = markWordsDone(changeWords(withWords(stopped(), "crow", "fox"), (held) => deselectWord(held, "fox")), true);

  const aside = setAside(record);
  const back = reloaded(aside);

  expect(back && readingSessionOf(resume(back, id))).toMatchObject({
    asksWords: true,
    words: [{ text: "crow", way: "typed" }],
    wordsLeftOut: ["fox"],
    wordsDone: true,
  });
});

test.each([
  ["with a summary", "A fox."],
  ["without a summary", ""],
])("DEVICE-019 the hand-in %s sends the words", (_name, summary) => {
  const record = handedIn(markWordsDone(withWords(stopped(), "crow"), true), summary);

  expect(summaryWrite(record)).toMatchObject({ unknownWords: [{ text: "crow", way: "typed" }] });
});

test("DEVICE-019 an empty list is sent as empty", () => {
  const record = handedIn(markWordsDone(stopped(), true));

  expect(summaryWrite(record)).toMatchObject({ unknownWords: [] });
});

test.each([
  ["without the goal", handedIn(markWordsDone(stopped(["comprehension"]), true))],
  ["with the step not done", handedIn(withWords(stopped(), "crow"))],
])("DEVICE-019 %s no list is sent", (_name, record) => {
  expect(summaryWrite(record)).not.toHaveProperty("unknownWords");
});

test("DEVICE-019 a reading session without the goal takes no word", () => {
  const record = stopped(["comprehension"]);

  expect(withWords(record, "crow")).toBe(record);
});

test("DEVICE-019 a record of an older build reads", () => {
  const record = stopped();

  expect(reloaded(record)).toEqual(record);
});

test.each([
  ["words", [{ text: 7 }]],
  ["words", [{ text: "crow", way: "shouted" }]],
  ["wordsLeftOut", [7]],
  ["words", "crow"],
])("DEVICE-019 an unreadable list %s costs only the words", (property, value) => {
  const record = markWordsDone(withWords(stopped(), "crow"), true);

  const back = reloadedWith(changeDraft(record, "A fox."), property, value);

  const shown = back && readingSessionOf(back);
  expect(shown).toMatchObject({ kind: "awaitingSummary", draft: "A fox." });
  expect(shown).not.toHaveProperty("words");
  expect(shown).not.toHaveProperty("wordsDone");
});

test("DEVICE-019 another account sees no word", () => {
  const record = withWords(stopped(), "crow");

  const stored: unknown = JSON.parse(JSON.stringify(storedForm({ record, changedAt: at })));

  expect(parseStoredRecord(stored, "00000000-0000-4000-8000-00000000000c")).toBeNull();
});

test("DEVICE-019 a refused summary that becomes the draft again keeps the words", () => {
  const sent = handedIn(markWordsDone(withWords(stopped(), "crow"), true));
  const [start, stop] = pendingWritesOf(sent);
  if (start === undefined || stop === undefined) {
    throw new Error("A start and a stop wait.");
  }
  const toSummary = settle(settle(sent, start, { kind: "confirmed" }), stop, { kind: "confirmed" });
  const summary = summaryWrite(toSummary);
  if (summary === undefined) {
    throw new Error("The summary waits.");
  }
  const refused = settle(toSummary, summary, { kind: "rejected", code: "summary_too_long" });

  expect(readingSessionOf(reopen(refused, id))).toMatchObject({
    kind: "awaitingSummary",
    words: [{ text: "crow", way: "typed" }],
    wordsDone: true,
  });
});
