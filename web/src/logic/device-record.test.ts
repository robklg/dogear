import { describe, expect, test } from "vitest";

import {
  adopt,
  canChangeSummary,
  canStart,
  changeDraft,
  discard,
  dismiss,
  elapsedMilliseconds,
  emptyRecord,
  finishBook,
  finishedWith,
  leaveSubmitted,
  markScanned,
  parseStoredRecord,
  pendingWritesOf,
  readingSessionOf,
  rejectionsOf,
  reopen,
  sendAgain,
  settle,
  startReading,
  stopReading,
  storedForm,
  submitSummary,
  tryAgain,
  type DeviceRecord,
  type PendingWrite,
  type Settlement,
} from "./device-record";
import type { RejectionCode } from "./ports";

const accountId = "00000000-0000-4000-8000-00000000000a";
const first = "00000000-0000-4000-8000-000000000001";
const second = "00000000-0000-4000-8000-000000000002";
const bookId = "00000000-0000-4000-8000-00000000000b";
const startedAt = "2026-03-14T16:00:00.000Z";
const stoppedAt = "2026-03-14T16:20:00.000Z";
const writtenAt = "2026-03-14T16:25:00.000Z";
const minutes = 60_000;
const t0 = Date.parse(startedAt);

const startWrite = { kind: "start", readingSessionId: first, bookId, startedAt } as const;
const stopWrite = { kind: "stop", readingSessionId: first, stoppedAt } as const;
const summaryWrite = {
  kind: "summary",
  readingSessionId: first,
  text: "A fox outwits a crow.",
  writtenAt,
} as const;
const confirmed: Settlement = { kind: "confirmed" };

const none = emptyRecord(accountId);
const reading = startReading(none, first, bookId, t0);
const awaitingSummary = stopReading(reading, t0 + 20 * minutes);
const drafted = changeDraft(awaitingSummary, "A fox outwits a crow.");
const submitted = submitSummary(drafted, t0 + 25 * minutes);
const replaced = startReading(submitted, second, bookId, t0 + 30 * minutes);

function refusedWith(code: RejectionCode): Settlement {
  return { kind: "rejected", code };
}

function allConfirmed(record: DeviceRecord, ...writes: PendingWrite[]): DeviceRecord {
  return writes.reduce((current, write) => settle(current, write, confirmed), record);
}

function kindsToSend(record: DeviceRecord): string[] {
  return pendingWritesOf(record).map((write) =>
    write.kind === "finish" ? "finish" : `${write.kind} ${write.readingSessionId === first ? "first" : "second"}`,
  );
}

function heldOf(record: DeviceRecord, id = first) {
  return record.sessions.find((session) => session.id === id);
}

describe("DEVICE-016 the goals of a reading session", () => {
  const goals = ["vocabulary", "comprehension"] as const;
  const withGoals = startReading(none, first, bookId, t0, goals);
  const stored = (record: DeviceRecord): unknown => JSON.parse(JSON.stringify(storedForm({ record, changedAt: t0 })));

  test("DEVICE-016 the goals are stored with the start and sent with it", () => {
    expect(pendingWritesOf(withGoals)).toEqual([{ ...startWrite, goals }]);
    expect(parseStoredRecord(stored(withGoals), accountId)?.record).toEqual(withGoals);
  });

  test("DEVICE-016 without a goal the start has no such property", () => {
    expect(pendingWritesOf(startReading(none, first, bookId, t0, []))).toStrictEqual([startWrite]);
  });

  test("DEVICE-016 a start that the core server lost is sent again with its goals", () => {
    const started = settle(withGoals, { ...startWrite, goals }, confirmed);

    const lost = sendAgain(started, first, "start", "reading_session_unknown");

    expect(pendingWritesOf(lost)).toEqual([{ ...startWrite, goals }]);
  });

  test("DEVICE-016 a reading session of another device keeps the goals of the core server", () => {
    const taken = adopt(none, { id: first, bookId, startedAt, goals: ["spelling", "reading_speed"] });

    expect(heldOf(taken)?.goals).toEqual(["reading_speed"]);
  });

  test.each<[string, unknown, readonly string[] | undefined]>([
    ["an unknown skill drops that skill alone", ["spelling", "vocabulary"], ["vocabulary"]],
    ["only unknown skills leave no goals", ["spelling"], undefined],
    ["a value that is no list leaves no goals", "vocabulary", undefined],
  ])("DEVICE-016 in a stored record %s", (_case, value, expected) => {
    const data = stored(withGoals) as { sessions: Record<string, unknown>[] };
    const changed = { ...data, sessions: data.sessions.map((session) => ({ ...session, goals: value })) };

    const read = parseStoredRecord(changed, accountId)?.record;

    expect(read?.sessions).toHaveLength(1);
    expect(read?.sessions[0]?.goals).toEqual(expected);
  });

  test("DEVICE-016 a record of an earlier build is read without goals", () => {
    expect(parseStoredRecord(stored(reading), accountId)?.record.sessions[0]).not.toHaveProperty("goals");
  });
});

describe("the states of a reading session on the device", () => {
  test("a device without a reading session has nothing to send", () => {
    expect(readingSessionOf(none)).toEqual({ kind: "none" });
    expect(pendingWritesOf(none)).toEqual([]);
    expect(rejectionsOf(none)).toEqual([]);
  });

  test("starting records the book and the moment, and the start is to send", () => {
    expect(readingSessionOf(reading)).toEqual({ kind: "reading", id: first, bookId, startedAt });
    expect(pendingWritesOf(reading)).toEqual([startWrite]);
  });

  test("stopping records the moment, opens an empty draft and the stop is to send", () => {
    expect(readingSessionOf(awaitingSummary)).toEqual({
      kind: "awaitingSummary",
      id: first,
      bookId,
      startedAt,
      stoppedAt,
      draft: "",
      scanned: false,
    });
    expect(pendingWritesOf(awaitingSummary)).toEqual([startWrite, stopWrite]);
  });

  test("SCAN-008 going on to the summary is recorded and sends nothing", () => {
    const done = markScanned(awaitingSummary, true);

    expect(readingSessionOf(done)).toHaveProperty("scanned", true);
    expect(pendingWritesOf(done)).toEqual(pendingWritesOf(awaitingSummary));
    expect(readingSessionOf(markScanned(done, false))).toHaveProperty("scanned", false);
    expect(markScanned(reading, true)).toBe(reading);
  });

  test("a finished book is to send, after the reading sessions", () => {
    const finished = finishBook(reading, bookId, t0);

    expect(pendingWritesOf(finished)).toEqual([startWrite, { kind: "finish", bookId, finishedAt: startedAt }]);
  });

  test("a change of the draft sends nothing", () => {
    expect(readingSessionOf(drafted)).toHaveProperty("draft", "A fox outwits a crow.");
    expect(pendingWritesOf(drafted)).toEqual(pendingWritesOf(awaitingSummary));
  });

  test("a draft loses the character that the core server refuses in every text", () => {
    expect(readingSessionOf(changeDraft(awaitingSummary, "A\u0000 fox"))).toHaveProperty("draft", "A fox");
  });

  test("submitting records the summary, which is to send after the stop", () => {
    expect(readingSessionOf(submitted)).toEqual({
      kind: "submitted",
      id: first,
      bookId,
      startedAt,
      stoppedAt,
      summary: "A fox outwits a crow.",
      left: false,
    });
    expect(pendingWritesOf(submitted)).toEqual([startWrite, stopWrite, summaryWrite]);
  });

  test.each([
    ["blank", " \n"],
    ["too long", "a".repeat(4_001)],
  ])("SCREEN-026 a draft that is %s is not handed in and stays whole", (_name, text) => {
    const record = changeDraft(awaitingSummary, text);

    expect(submitSummary(record, t0)).toBe(record);
    expect(readingSessionOf(record)).toHaveProperty("draft", text);
  });

  test("leaving the submitted reading session is recorded and sends nothing", () => {
    const left = leaveSubmitted(submitted);

    expect(readingSessionOf(left)).toEqual({ ...readingSessionOf(submitted), left: true });
    expect(pendingWritesOf(left)).toEqual(pendingWritesOf(submitted));
  });

  test.each([
    ["none", none],
    ["reading", reading],
    ["awaiting summary", awaitingSummary],
    ["a reading session that was left", leaveSubmitted(submitted)],
  ])("leaving changes nothing for %s", (_name, record) => {
    expect(leaveSubmitted(record)).toBe(record);
  });

  test("a stop before the start is recorded at the start", () => {
    expect(readingSessionOf(stopReading(reading, t0 - 5 * minutes))).toHaveProperty("stoppedAt", startedAt);
  });

  test("a summary before the stop is recorded at the stop", () => {
    expect(pendingWritesOf(submitSummary(drafted, t0)).at(-1)).toHaveProperty("writtenAt", stoppedAt);
  });

  test.each([
    ["stopReading", none, (record: DeviceRecord) => stopReading(record, t0)],
    ["stopReading", awaitingSummary, (record: DeviceRecord) => stopReading(record, t0)],
    ["changeDraft", reading, (record: DeviceRecord) => changeDraft(record, "A fox")],
    ["submitSummary", reading, (record: DeviceRecord) => submitSummary(record, t0)],
    ["submitSummary", submitted, (record: DeviceRecord) => submitSummary(record, t0)],
  ])("%s changes nothing in a state it does not apply to", (_name, record, change) => {
    expect(change(record)).toBe(record);
  });
});

describe("one reading session at a time", () => {
  test.each([
    ["none", none, true],
    ["reading", reading, false],
    ["awaiting summary", awaitingSummary, false],
    ["submitted", submitted, true],
  ])("in the state %s, whether a reading session can start is %s", (_name, record, expected) => {
    expect(canStart(readingSessionOf(record))).toBe(expected);
  });

  test("a reading session does not start before the summary of the previous one is submitted", () => {
    expect(startReading(reading, second, bookId, t0)).toBe(reading);
    expect(startReading(awaitingSummary, second, bookId, t0)).toBe(awaitingSummary);
  });

  test("a reading session starts while the previous one still waits", () => {
    expect(readingSessionOf(replaced)).toHaveProperty("id", second);
    expect(kindsToSend(replaced)).toEqual(["start first", "stop first", "summary first", "start second"]);
  });
});

describe("the answer to a write", () => {
  test("a confirmed write is sent no more", () => {
    const settled = settle(submitted, startWrite, confirmed);

    expect(pendingWritesOf(settled)).toEqual([stopWrite, summaryWrite]);
    expect(rejectionsOf(settled)).toEqual([]);
    expect(readingSessionOf(settled)).toEqual(readingSessionOf(submitted));
  });

  test("DEVICE-007 a start that is refused for a book that is unknown stays to send, and reading goes on", () => {
    const settled = settle(reading, startWrite, refusedWith("book_unknown"));

    expect(readingSessionOf(settled)).toEqual(readingSessionOf(reading));
    expect(pendingWritesOf(settled)).toEqual([startWrite]);
    expect(rejectionsOf(settled)).toEqual([]);
    expect(heldOf(settled)?.refusal).toMatchObject({ code: "book_unknown", final: false });
    expect(heldOf(settle(settled, startWrite, confirmed))?.refusal).toBeNull();
  });

  test("DEVICE-007 a start that is refused for good keeps the reading session and its time, and sends nothing", () => {
    const settled = settle(reading, startWrite, refusedWith("reading_session_conflict"));
    const handedIn = submitSummary(
      changeDraft(stopReading(settled, t0 + 20 * minutes), summaryWrite.text),
      t0 + 25 * minutes,
    );

    expect(readingSessionOf(handedIn)).toEqual(readingSessionOf(submitted));
    expect(pendingWritesOf(handedIn)).toEqual([]);
    expect(rejectionsOf(handedIn)).toMatchObject([{ kind: "start", code: "reading_session_conflict" }]);
  });

  test("DEVICE-006 a reading session that the core server does not know is sent from its start", () => {
    const started = allConfirmed(submitted, startWrite);

    expect(kindsToSend(settle(started, stopWrite, refusedWith("reading_session_unknown")))).toEqual([
      "start first",
      "stop first",
      "summary first",
    ]);
  });

  test("DEVICE-006 a summary that the core server does not await is sent after the stop once more", () => {
    const stopped = allConfirmed(submitted, startWrite, stopWrite);

    const lacksStop = settle(stopped, summaryWrite, refusedWith("reading_session_not_awaiting_summary"));

    expect(kindsToSend(lacksStop)).toEqual(["stop first", "summary first"]);
    expect(kindsToSend(allConfirmed(lacksStop, stopWrite))).toEqual(["summary first"]);
  });

  test("DEVICE-006 a stop that the core server is past counts as confirmed", () => {
    const started = allConfirmed(submitted, startWrite);

    const past = settle(started, stopWrite, refusedWith("reading_session_not_reading"));

    expect(kindsToSend(past)).toEqual(["summary first"]);
    expect(rejectionsOf(past)).toEqual([]);
  });

  test("DEVICE-006 a summary is kept when the core server is past the stop and does not await it", () => {
    const started = allConfirmed(submitted, startWrite);
    const past = settle(started, stopWrite, refusedWith("reading_session_not_reading"));

    const holdsAnother = settle(past, summaryWrite, refusedWith("reading_session_not_awaiting_summary"));

    expect(kindsToSend(holdsAnother)).toEqual([]);
    expect(heldOf(holdsAnother)?.summary?.text).toBe(summaryWrite.text);
    expect(rejectionsOf(holdsAnother)).toHaveLength(1);
  });

  test.each(["summary_blank", "summary_too_long"] as const)("a summary refused as %s returns as the draft", (code) => {
    const settled = settle(allConfirmed(submitted, startWrite, stopWrite), summaryWrite, refusedWith(code));

    // The reader repairs the summary: they are not asked for the pages again.
    expect(readingSessionOf(settled)).toEqual({
      ...readingSessionOf(awaitingSummary),
      draft: summaryWrite.text,
      scanned: true,
    });
    expect(rejectionsOf(settled)).toMatchObject([{ kind: "summary", code }]);

    const again = submitSummary(changeDraft(settled, "A fox wins."), t0 + 26 * minutes);
    expect(rejectionsOf(again)).toEqual([]);
    expect(pendingWritesOf(again)).toMatchObject([{ kind: "summary", text: "A fox wins." }]);
  });

  test("DEVICE-007 a refused summary of an earlier reading session is kept with its text", () => {
    const settled = settle(
      allConfirmed(replaced, startWrite, stopWrite),
      summaryWrite,
      refusedWith("summary_too_long"),
    );

    expect(readingSessionOf(settled)).toEqual(readingSessionOf(replaced));
    expect(heldOf(settled)?.summary?.text).toBe(summaryWrite.text);
    expect(kindsToSend(settled)).toEqual(["start second"]);
  });

  test("a refused finished book is told, and forgotten once the reader has read it", () => {
    const finished = finishBook(none, bookId, t0);
    const write = { kind: "finish", bookId, finishedAt: startedAt } as const;

    const settled = settle(finished, write, refusedWith("book_unknown"));
    const [rejection] = rejectionsOf(settled);

    expect(pendingWritesOf(settled)).toEqual([]);
    expect(rejection).toMatchObject({ kind: "finish", code: "book_unknown", readingSessionId: null });
    expect(rejection === undefined ? null : dismiss(settled, rejection)).toEqual(none);
    expect(settle(finished, write, confirmed)).toEqual(none);
  });

  test("a dismissed refusal is told no more, and the reading session stays", () => {
    const settled = settle(submitted, startWrite, refusedWith("reading_session_conflict"));
    const [rejection] = rejectionsOf(settled);

    const dismissed = rejection === undefined ? none : dismiss(settled, rejection);

    expect(rejectionsOf(dismissed)).toEqual([]);
    expect(heldOf(dismissed)).toMatchObject({ summary: { text: summaryWrite.text }, refusal: { final: true } });
  });

  test("DEVICE-009 the answer to a write leaves the writes of another reading session", () => {
    const startOfNext = { ...startWrite, readingSessionId: second, startedAt: "2026-03-14T16:30:00.000Z" };

    expect(kindsToSend(settle(replaced, startOfNext, confirmed))).toEqual(["start first", "stop first", "summary first"]);
  });

  test.each<[string, PendingWrite]>([
    ["another book", { ...startWrite, bookId: second }],
    ["another start", { ...startWrite, startedAt: stoppedAt }],
    ["a stop that is not due", stopWrite],
    ["another reading session", { ...startWrite, readingSessionId: second }],
    ["another finished book", { kind: "finish", bookId, finishedAt: startedAt }],
  ])("the answer to a write with %s than the next one changes nothing", (_name, write) => {
    expect(settle(submitted, write, confirmed)).toBe(submitted);
    expect(settle(submitted, write, refusedWith("request_malformed"))).toBe(submitted);
  });

  test("the answer to a write that was confirmed or discarded meanwhile changes nothing", () => {
    const done = allConfirmed(submitted, startWrite, stopWrite, summaryWrite);

    expect(settle(done, summaryWrite, refusedWith("summary_too_long"))).toBe(done);
    expect(settle(none, startWrite, refusedWith("reading_session_conflict"))).toBe(none);
  });
});

describe("what the core server lost", () => {
  const done = allConfirmed(submitted, startWrite, stopWrite, summaryWrite);

  test.each([
    ["start", ["start first", "stop first", "summary first"]],
    ["stop", ["stop first", "summary first"]],
    ["summary", ["summary first"]],
  ] as const)("DEVICE-006 is sent again from the %s on", (from, kinds) => {
    expect(kindsToSend(sendAgain(done, first, from, "reading_session_unknown"))).toEqual(kinds);
  });

  test("DEVICE-006 is not queued twice, and not while the reader decides", () => {
    const pending = allConfirmed(submitted, startWrite);
    const kept = settle(submitted, startWrite, refusedWith("reading_session_conflict"));

    expect(sendAgain(pending, first, "stop", "reading_session_not_stopped")).toBe(pending);
    expect(sendAgain(kept, first, "start", "reading_session_unknown")).toBe(kept);
    expect(sendAgain(done, second, "start", "reading_session_unknown")).toBe(done);
  });

  test("DEVICE-007 is kept for the reader when the device lacks the start too", () => {
    const lacking = { ...done, sessions: done.sessions.map((session) => ({ ...session, bookId: null })) };

    const kept = sendAgain(lacking, first, "start", "reading_session_unknown");

    expect(pendingWritesOf(kept)).toEqual([]);
    expect(rejectionsOf(kept)).toMatchObject([{ code: "reading_session_unknown" }]);
  });
});

describe("a refusal that the reader decides on", () => {
  const conflict = settle(submitted, startWrite, refusedWith("reading_session_conflict"));
  const tooLong = settle(allConfirmed(replaced, startWrite, stopWrite), summaryWrite, refusedWith("summary_too_long"));

  test("DEVICE-007 trying again sends all that the device holds", () => {
    expect(kindsToSend(tryAgain(conflict, first))).toEqual(["start first", "stop first", "summary first"]);
    expect(tryAgain(submitted, first)).toBe(submitted);
  });

  test("DEVICE-007 discarding forgets the reading session and no other", () => {
    expect(discard(conflict, first)).toEqual(none);
    expect(discard(tooLong, first).sessions.map(({ id }) => id)).toEqual([second]);
    expect(discard(conflict, second)).toBe(conflict);
  });

  test("the summary of an earlier reading session is changed once no other is open", () => {
    const free = submitSummary(changeDraft(stopReading(tooLong, t0 + 40 * minutes), "The crow learns."), t0 + 41 * minutes);
    const held = heldOf(free);

    expect(held !== undefined && canChangeSummary(held)).toBe(true);
    expect(reopen(tooLong, first)).toBe(tooLong);
    expect(readingSessionOf(reopen(free, first))).toMatchObject({
      kind: "awaitingSummary",
      id: first,
      draft: summaryWrite.text,
      scanned: true,
    });
    expect(reopen(conflict, first)).toBe(conflict);
  });
});

test("a reading session is finished with once it is confirmed, not shown and without photos that wait", () => {
  const done = allConfirmed(replaced, startWrite, stopWrite, summaryWrite);

  expect(finishedWith(done, new Set())).toEqual([first]);
  expect(finishedWith(done, new Set([first]))).toEqual([]);
  expect(finishedWith(replaced, new Set())).toEqual([]);
  expect(finishedWith(allConfirmed(submitted, startWrite, stopWrite, summaryWrite), new Set())).toEqual([]);
});

describe("elapsed reading time", () => {
  test("is zero without a reading session", () => {
    expect(elapsedMilliseconds(readingSessionOf(none), t0)).toBe(0);
  });

  test("runs from the start to the current moment while reading", () => {
    expect(elapsedMilliseconds(readingSessionOf(reading), t0 + 7 * minutes)).toBe(7 * minutes);
  });

  test("is zero when the clock of the device lies before the start", () => {
    expect(elapsedMilliseconds(readingSessionOf(reading), t0 - minutes)).toBe(0);
  });

  test.each([
    ["awaiting summary", awaitingSummary],
    ["submitted", submitted],
  ])("runs from the start to the stop in the state %s", (_name, record) => {
    expect(elapsedMilliseconds(readingSessionOf(record), t0 + 90 * minutes)).toBe(20 * minutes);
  });
});

describe("a record read from storage", () => {
  function reread(value: unknown, account = accountId): DeviceRecord | null {
    const stored: unknown = JSON.parse(JSON.stringify(value));
    return parseStoredRecord(stored, account)?.record ?? null;
  }

  const refusal = settle(submitted, startWrite, refusedWith("reading_session_conflict"));
  const refusedFinish = settle(
    finishBook(none, bookId, t0),
    { kind: "finish", bookId, finishedAt: startedAt },
    refusedWith("book_unknown"),
  );
  test.each([
    ["none", none],
    ["reading", reading],
    ["awaiting summary", drafted],
    ["submitted", submitted],
    ["left", leaveSubmitted(submitted)],
    ["two reading sessions", replaced],
    ["a refusal", refusal],
    ["a refused finished book", refusedFinish],
  ])("is the record that was stored, with %s", (_name, record) => {
    expect(reread(record)).toEqual(record);
  });

  test("is absent when another account made it", () => {
    expect(reread(reading, second)).toBeNull();
  });

  test("DEVICE-007 sends a write again whose refusal it cannot read", () => {
    const [session] = refusal.sessions;
    const unknown = { ...refusal, sessions: [{ ...session, refusal: { ...session?.refusal, code: "teapot" } }] };

    const record = reread(unknown);

    expect(record === null ? [] : kindsToSend(record)).toEqual(["start first", "stop first", "summary first"]);
  });

  const [held] = submitted.sessions;
  test.each<[string, unknown]>([
    ["nothing", null],
    ["text", "reading"],
    ["a list", []],
    ["a version that this code does not know", { ...none, version: 3 }],
    ["no reading sessions", { ...none, sessions: undefined }],
    ["reading sessions that are no list", { ...none, sessions: {} }],
    ["a reading session that is none", { ...none, sessions: ["reading"] }],
    ["a reading session without an identifier", { ...none, sessions: [{ ...held, id: 5 }] }],
    ["a book that is no text", { ...none, sessions: [{ ...held, bookId: 5 }] }],
    ["a start that is no moment", { ...none, sessions: [{ ...held, startedAt: "soon" }] }],
    ["a stop that is no moment", { ...none, sessions: [{ ...held, stoppedAt: 5 }] }],
    ["no draft", { ...none, sessions: [{ ...held, draft: null }] }],
    ["a mark that is none", { ...none, sessions: [{ ...held, left: "yes" }] }],
    ["an unknown step", { ...none, sessions: [{ ...held, confirmed: "paused" }] }],
    ["a summary without its moment", { ...none, sessions: [{ ...held, summary: { text: "A fox" } }] }],
    ["a summary that is no summary", { ...none, sessions: [{ ...held, summary: "A fox" }] }],
    ["a finished book without its moment", { ...none, finishes: [{ bookId }] }],
    ["a finished book that is none", { ...none, finishes: [5] }],
    ["an unknown way to say what it shows", { ...none, shownId: 5 }],
  ])("is absent when it holds %s", (_name, stored) => {
    expect(reread(stored)).toBeNull();
  });
});

describe("the moment of the last change of a stored record", () => {
  test("is stored with the record and read back with it", () => {
    const stored: unknown = JSON.parse(JSON.stringify(storedForm({ record: drafted, changedAt: t0 })));

    expect(parseStoredRecord(stored, accountId)).toEqual({ record: drafted, changedAt: t0 });
  });

  test.each<[string, unknown]>([
    ["no moment", drafted],
    ["a moment that is no number", { ...drafted, changedAt: "noon" }],
  ])("is the earliest one when the record holds %s", (_name, stored) => {
    expect(parseStoredRecord(stored, accountId)).toEqual({ record: drafted, changedAt: 0 });
  });
});

const completionWrite = { kind: "summary", readingSessionId: first, text: "", writtenAt } as const;
const handedInBlank = submitSummary(changeDraft(awaitingSummary, "  "), t0 + 25 * minutes, true);

describe("a reading session without a summary", () => {
  test("SCREEN-031 a blank summary that may be left out is handed in without a text", () => {
    expect(readingSessionOf(handedInBlank)).toMatchObject({ kind: "submitted", summary: "" });
    expect(pendingWritesOf(handedInBlank).at(-1)).toEqual(completionWrite);
    expect(parseStoredRecord(storedForm({ record: handedInBlank, changedAt: t0 }), accountId)?.record).toEqual(
      handedInBlank,
    );
  });

  test("SCREEN-031 a text is handed in as a summary, also where it may be left out", () => {
    expect(submitSummary(drafted, t0 + 25 * minutes, true)).toEqual(submitted);
  });

  test("SCREEN-026 a blank summary that is asked stays the draft", () => {
    const blank = changeDraft(awaitingSummary, "  ");

    expect(submitSummary(blank, t0 + 25 * minutes)).toBe(blank);
  });

  test("DEVICE-006 a hand-in that the core server does not await is sent after the stop once more", () => {
    const stopped = allConfirmed(handedInBlank, startWrite, stopWrite);

    const lacksStop = settle(stopped, completionWrite, refusedWith("reading_session_not_awaiting_summary"));

    expect(kindsToSend(lacksStop)).toEqual(["stop first", "summary first"]);
  });

  test("DEVICE-007 a hand-in before the stop, by a wrong clock, is kept and told", () => {
    const stopped = allConfirmed(handedInBlank, startWrite, stopWrite);

    const settled = settle(stopped, completionWrite, refusedWith("reading_session_completed_before_stop"));

    expect(kindsToSend(settled)).toEqual([]);
    expect(rejectionsOf(settled)).toMatchObject([{ code: "reading_session_completed_before_stop" }]);
  });

  test("DEVICE-012 a hand-in without a text that another device made first is forgotten without a word", () => {
    const started = allConfirmed(handedInBlank, startWrite);
    const past = settle(started, stopWrite, refusedWith("reading_session_not_reading"));

    const refused = settle(past, completionWrite, refusedWith("reading_session_not_awaiting_summary"));

    expect(rejectionsOf(refused)).toEqual([]);
    expect(finishedWith(refused, new Set())).toEqual([first]);
  });
});
