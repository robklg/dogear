import { describe, expect, test } from "vitest";

import {
  answerQuestion,
  completePages,
  emptyRecord,
  finishedWith,
  forget,
  parseStoredRecord,
  pendingWritesOf,
  settle,
  startReading,
  stateReadingTime,
  stopReading,
  storedForm,
  submitSummary,
  changeDraft,
  type DeviceRecord,
  type PendingWrite,
} from "./device-record";
import { languageCodeOf } from "./languages";

const accountId = "00000000-0000-4000-8000-00000000000a";
const session = "00000000-0000-4000-8000-000000000001";
const bookId = "00000000-0000-4000-8000-00000000000b";
const question = "00000000-0000-4000-8000-00000000000c";
const none: ReadonlySet<string> = new Set();
const dutch = languageCodeOf("nl") ?? expect.fail("no code");
const english = languageCodeOf("en") ?? expect.fail("no code");

function handedIn(): DeviceRecord {
  const started = startReading(emptyRecord(accountId), session, bookId, 0);
  const stopped = stopReading(started, 60_000);
  return submitSummary(changeDraft(stopped, "A fox ran."), 120_000);
}

function sent(record: DeviceRecord): DeviceRecord {
  return pendingWritesOf(record).reduce((next, write) => settle(next, write, { kind: "confirmed" }), record);
}

function kinds(record: DeviceRecord): readonly PendingWrite["kind"][] {
  return pendingWritesOf(record).map(({ kind }) => kind);
}

describe("DEVICE-014 a stated reading time is kept until answered", () => {
  const written = (record: DeviceRecord): Record<string, unknown> => ({ ...storedForm({ record, changedAt: 0 }) });
  const readBack = (value: unknown): DeviceRecord =>
    parseStoredRecord(value, accountId)?.record ?? expect.fail("not read");
  const times = (record: DeviceRecord): number[] =>
    pendingWritesOf(record).flatMap((write) => (write.kind === "readingTime" ? [write.minutes] : []));
  const confirm = (record: DeviceRecord, write: PendingWrite | undefined): DeviceRecord =>
    settle(record, write ?? expect.fail("no write"), { kind: "confirmed" });

  test("it follows the hand-in, survives a reload, and only the last one is sent", () => {
    const stated = stateReadingTime(stateReadingTime(handedIn(), session, 20), session, 30);

    expect(kinds(stated)).toEqual(["start", "stop", "summary", "readingTime"]);
    expect(times(readBack(written(stated)))).toEqual([30]);
  });

  test("one that is stated while another is sent stays", () => {
    const record = stateReadingTime(forget(sent(handedIn()), session), session, 20);
    const onItsWay = pendingWritesOf(record)[0];

    expect(times(confirm(stateReadingTime(record, session, 30), onItsWay))).toEqual([30]);
    expect(times(confirm(record, onItsWay))).toEqual([]);
  });

  test("a refusal that is final drops it", () => {
    const record = stateReadingTime(forget(sent(handedIn()), session), session, 20);
    const write = pendingWritesOf(record)[0] ?? expect.fail("no write");

    expect(times(settle(record, write, { kind: "rejected", code: "reading_time_too_long" }))).toEqual([]);
  });

  test("a record that an earlier version stored holds none", () => {
    const { readingTimes, ...earlier } = written(handedIn());

    expect(readingTimes).toEqual([]);
    expect(readBack(earlier).readingTimes).toEqual([]);
  });
});

describe("DEVICE-014 answers and the complete pages are kept until answered", () => {
  test("the message that the pages are complete follows the hand-in, once", () => {
    const told = completePages(handedIn(), none, dutch);

    expect(kinds(told)).toEqual(["start", "stop", "summary", "pagesComplete"]);
    expect(completePages(told, none, english)).toBe(told);
  });

  test("a reading session with a photo that waits is not told complete", () => {
    const record = handedIn();

    expect(completePages(record, new Set([session]), dutch)).toBe(record);
  });

  test("an answer is kept once for a question, also after the reading session left the device", () => {
    const record = forget(sent(handedIn()), session);
    const answered = answerQuestion(record, session, question, 2);

    expect(pendingWritesOf(answered)).toEqual([
      { kind: "answer", readingSessionId: session, questionId: question, option: 2 },
    ]);
    expect(answerQuestion(answered, session, question, 0)).toBe(answered);
    expect(pendingWritesOf(sent(answered))).toEqual([]);
  });

  test("the message stays when the reading session is forgotten", () => {
    const told = sent(handedIn());
    const record = completePages(told, none, dutch);

    expect(kinds(forget(record, session))).toEqual(["pagesComplete"]);
    expect(finishedWith({ ...record, shownId: null }, none)).toEqual([session]);
  });

  test.each(["question_unknown", "question_answered"] as const)("an answer refused with %s is dropped", (code) => {
    const record = answerQuestion(sent(handedIn()), session, question, 1);
    const [write] = pendingWritesOf(record);

    expect(write && pendingWritesOf(settle(record, write, { kind: "rejected", code }))).toEqual([]);
  });

  test("a core server that lacks the reading session gets it again before the message", () => {
    const record = completePages(sent(handedIn()), none, dutch);
    const [write] = pendingWritesOf(record);
    const refused = write && settle(record, write, { kind: "rejected", code: "reading_session_unknown" });

    expect(refused && kinds(refused)).toEqual(["start", "stop", "summary", "pagesComplete"]);
  });

  test("they are read back from the storage, and a record without them is read too", () => {
    const record = answerQuestion(completePages(handedIn(), none, dutch), session, question, 1);
    const stored: unknown = JSON.parse(JSON.stringify(storedForm({ record, changedAt: 1 })));
    const { answers, completions, ...older } = record;

    expect(parseStoredRecord(stored, accountId)?.record).toEqual(record);
    expect(parseStoredRecord(older, accountId)?.record).toEqual({ ...older, answers: [], completions: [] });
    expect([answers.length, completions.length]).toEqual([1, 1]);
  });
});
