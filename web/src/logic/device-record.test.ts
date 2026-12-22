import { describe, expect, test } from "vitest";

import {
  canStart,
  changeDraft,
  dismiss,
  elapsedMilliseconds,
  emptyRecord,
  finishBook,
  leaveSubmitted,
  markScanned,
  parseRecord,
  parseStoredRecord,
  rejectionKey,
  settle,
  startReading,
  stopReading,
  storedForm,
  submitSummary,
  type DeviceRecord,
  type PendingWrite,
} from "./device-record";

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

const none = emptyRecord(accountId);
const reading = startReading(none, first, bookId, t0);
const awaitingSummary = stopReading(reading, t0 + 20 * minutes);
const drafted = changeDraft(awaitingSummary, "A fox outwits a crow.");
const submitted = submitSummary(drafted, t0 + 25 * minutes);

describe("the states of a reading session on the device", () => {
  test("a device without a reading session has nothing to send", () => {
    expect(none).toEqual({
      version: 1,
      accountId,
      readingSession: { kind: "none" },
      outbox: [],
      rejections: [],
    });
  });

  test("starting records the book and the moment, and queues the start", () => {
    expect(reading.readingSession).toEqual({ kind: "reading", id: first, bookId, startedAt });
    expect(reading.outbox).toEqual([startWrite]);
  });

  test("stopping records the moment, opens an empty draft and queues the stop", () => {
    expect(awaitingSummary.readingSession).toEqual({
      kind: "awaitingSummary",
      id: first,
      bookId,
      startedAt,
      stoppedAt,
      draft: "",
      scanned: false,
    });
    expect(awaitingSummary.outbox).toEqual([startWrite, stopWrite]);
  });

  test("SCAN-008 going on to the summary is recorded and queues nothing", () => {
    const done = markScanned(awaitingSummary, true);

    expect(done.readingSession).toHaveProperty("scanned", true);
    expect(done.outbox).toBe(awaitingSummary.outbox);
    expect(markScanned(done, false).readingSession).toHaveProperty("scanned", false);
    expect(markScanned(reading, true)).toBe(reading);
  });

  test("a stored reading session without the mark is at the summary", () => {
    // JSON leaves out a member that is undefined, as a record of before the mark does.
    const before = { ...awaitingSummary.readingSession, scanned: undefined };
    const stored: unknown = JSON.parse(JSON.stringify({ ...awaitingSummary, readingSession: before }));

    const parsed = parseRecord(stored, accountId);

    expect(parsed?.readingSession).toHaveProperty("scanned", true);
  });

  test("SCAN-005 a finished book is queued and survives a reload", () => {
    const finished = finishBook(none, bookId, t0);

    expect(finished.outbox).toEqual([{ kind: "finish", bookId, finishedAt: startedAt }]);
    expect(parseRecord(JSON.parse(JSON.stringify(finished)), accountId)).toEqual(finished);
  });

  test("a change of the draft queues nothing", () => {
    expect(drafted.readingSession).toHaveProperty("draft", "A fox outwits a crow.");
    expect(drafted.outbox).toEqual(awaitingSummary.outbox);
  });

  test("submitting records the summary and queues it after the stop", () => {
    expect(submitted.readingSession).toEqual({
      kind: "submitted",
      id: first,
      bookId,
      startedAt,
      stoppedAt,
      summary: "A fox outwits a crow.",
      left: false,
    });
    expect(submitted.outbox).toEqual([startWrite, stopWrite, summaryWrite]);
  });

  test("leaving the submitted reading session is recorded and queues nothing", () => {
    const left = leaveSubmitted(submitted);

    expect(left.readingSession).toEqual({ ...submitted.readingSession, left: true });
    expect(left.outbox).toEqual(submitted.outbox);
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
    const stopped = stopReading(reading, t0 - 5 * minutes);

    expect(stopped.readingSession).toHaveProperty("stoppedAt", startedAt);
  });

  test("a summary before the stop is recorded at the stop", () => {
    const early = submitSummary(drafted, t0);

    expect(early.outbox.at(-1)).toHaveProperty("writtenAt", stoppedAt);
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
    expect(canStart(record.readingSession)).toBe(expected);
  });

  test("a reading session does not start before the summary of the previous one is submitted", () => {
    expect(startReading(reading, second, bookId, t0)).toBe(reading);
    expect(startReading(awaitingSummary, second, bookId, t0)).toBe(awaitingSummary);
  });

  test("a reading session starts while the previous summary waits in the outbox", () => {
    const next = startReading(submitted, second, bookId, t0 + 30 * minutes);

    expect(next.readingSession).toHaveProperty("id", second);
    const named = next.outbox.map((write) => (write.kind === "finish" ? "" : `${write.kind} ${write.readingSessionId}`));
    expect(named).toEqual([
      `start ${first}`,
      `stop ${first}`,
      `summary ${first}`,
      `start ${second}`,
    ]);
  });
});

describe("the answer to a write", () => {
  test("a confirmed write leaves the outbox", () => {
    const settled = settle(submitted, startWrite, { kind: "confirmed" });

    expect(settled.outbox).toEqual([stopWrite, summaryWrite]);
    expect(settled.rejections).toEqual([]);
    expect(settled.readingSession).toEqual(submitted.readingSession);
  });

  test("a rejected write leaves the outbox and its code is kept", () => {
    const settled = settle(awaitingSummary, startWrite, { kind: "rejected", code: "book_unknown" });

    expect(settled.outbox).toEqual([stopWrite]);
    expect(settled.rejections).toEqual([{ write: startWrite, code: "book_unknown" }]);
  });

  test("a rejected start ends the reading session that the device shows as reading", () => {
    const settled = settle(reading, startWrite, { kind: "rejected", code: "book_unknown" });

    expect(settled.readingSession).toEqual({ kind: "none" });
    expect(settled.outbox).toEqual([]);
    expect(settled.rejections).toEqual([{ write: startWrite, code: "book_unknown" }]);
    expect(canStart(settled.readingSession)).toBe(true);
  });

  test.each([
    ["stopped", awaitingSummary],
    ["submitted", submitted],
  ])("a rejected start leaves a reading session that the reader has %s", (_name, record) => {
    const settled = settle(record, startWrite, { kind: "rejected", code: "book_unknown" });

    expect(settled.readingSession).toEqual(record.readingSession);
  });

  test("a rejected start of an earlier reading session leaves the one that the device shows", () => {
    const next = startReading(submitted, second, bookId, t0 + 30 * minutes);

    const settled = settle(next, startWrite, { kind: "rejected", code: "book_unknown" });

    expect(settled.readingSession).toEqual(next.readingSession);
  });

  test.each(["summary_blank", "summary_too_long"] as const)(
    "a summary rejected as %s returns as the draft",
    (code) => {
      const settled = settle(submitted, summaryWrite, { kind: "rejected", code });

      expect(settled.readingSession).toEqual({
        ...awaitingSummary.readingSession,
        draft: summaryWrite.text,
        // The reader repairs the summary: they are not asked for the pages again.
        scanned: true,
      });
      expect(settled.rejections).toEqual([{ write: summaryWrite, code }]);
    },
  );

  test("a summary rejected for a reason the reader cannot repair stays submitted", () => {
    const settled = settle(submitted, summaryWrite, { kind: "rejected", code: "reading_session_unknown" });

    expect(settled.readingSession).toEqual(submitted.readingSession);
  });

  test("a rejected summary of an earlier reading session keeps its text in the rejection", () => {
    const next = startReading(submitted, second, bookId, t0 + 30 * minutes);

    const settled = settle(next, summaryWrite, { kind: "rejected", code: "summary_too_long" });

    expect(settled.readingSession).toEqual(next.readingSession);
    expect(settled.rejections).toEqual([{ write: summaryWrite, code: "summary_too_long" }]);
  });

  test("submitting again replaces the rejection of the earlier summary", () => {
    const stopConfirmed = [startWrite, stopWrite].reduce<DeviceRecord>(
      (record, write) => settle(record, write, { kind: "confirmed" }),
      submitted,
    );
    const rejected = settle(stopConfirmed, summaryWrite, { kind: "rejected", code: "summary_too_long" });
    const shorter = changeDraft(rejected, "A fox wins.");

    const again = submitSummary(shorter, t0 + 26 * minutes);

    expect(again.rejections).toEqual([]);
    expect(again.outbox).toEqual([
      {
        kind: "summary",
        readingSessionId: first,
        text: "A fox wins.",
        writtenAt: "2026-03-14T16:26:00.000Z",
      },
    ]);
  });

  test("submitting again leaves the other rejections", () => {
    const tooLong = { kind: "rejected", code: "summary_too_long" } as const;
    const next = startReading(submitted, second, bookId, t0 + 30 * minutes);
    const startOfNext = next.outbox.at(-1) ?? startWrite;
    const earlierRejected = settle(stopReading(next, t0 + 40 * minutes), summaryWrite, tooLong);
    const startRejected = settle(earlierRejected, startOfNext, { kind: "rejected", code: "book_unknown" });
    const resubmitted = submitSummary(startRejected, t0 + 45 * minutes);
    const summaryOfNext = resubmitted.outbox.at(-1) ?? summaryWrite;
    const rejected = settle(resubmitted, summaryOfNext, tooLong);
    expect(rejected.rejections).toHaveLength(3);

    const again = submitSummary(rejected, t0 + 46 * minutes);

    expect(again.rejections).toEqual([
      { write: summaryWrite, code: "summary_too_long" },
      { write: startOfNext, code: "book_unknown" },
    ]);
  });

  test("a rejection that a reader dismissed is gone, and the other rejections stay", () => {
    const startRejected = settle(submitted, startWrite, { kind: "rejected", code: "book_unknown" });
    const bothRejected = settle(startRejected, stopWrite, {
      kind: "rejected",
      code: "reading_session_unknown",
    });

    const dismissed = dismiss(bothRejected, { write: startWrite, code: "book_unknown" });

    expect(dismissed.rejections).toEqual([{ write: stopWrite, code: "reading_session_unknown" }]);
  });

  test("a confirmed write leaves the writes of another reading session in the outbox", () => {
    const next = startReading(submitted, second, bookId, t0 + 30 * minutes);
    const startOfNext = { ...startWrite, readingSessionId: second, startedAt: "2026-03-14T16:30:00.000Z" };

    const settled = settle(next, startOfNext, { kind: "confirmed" });

    expect(settled.outbox).toEqual([startWrite, stopWrite, summaryWrite]);
  });

  test.each<[string, PendingWrite]>([
    ["another book", { ...startWrite, bookId: second }],
    ["another start", { ...startWrite, startedAt: stoppedAt }],
    ["another stop", { ...stopWrite, stoppedAt: writtenAt }],
    ["another text", { ...summaryWrite, text: "A crow loses." }],
    ["another moment of writing", { ...summaryWrite, writtenAt: "2026-03-14T16:26:00.000Z" }],
  ])("the answer to a write with %s than the one in the outbox changes nothing", (_name, write) => {
    expect(settle(submitted, write, { kind: "confirmed" })).toBe(submitted);
    expect(settle(submitted, write, { kind: "rejected", code: "summary_too_long" })).toBe(submitted);
  });

  test("the answer to a write that has left the outbox changes nothing", () => {
    const confirmed = settle(submitted, summaryWrite, { kind: "confirmed" });

    expect(settle(confirmed, summaryWrite, { kind: "rejected", code: "summary_too_long" })).toBe(confirmed);
  });
});

describe("elapsed reading time", () => {
  test("is zero without a reading session", () => {
    expect(elapsedMilliseconds(none.readingSession, t0)).toBe(0);
  });

  test("runs from the start to the current moment while reading", () => {
    expect(elapsedMilliseconds(reading.readingSession, t0 + 7 * minutes)).toBe(7 * minutes);
  });

  test("is zero when the clock of the device lies before the start", () => {
    expect(elapsedMilliseconds(reading.readingSession, t0 - minutes)).toBe(0);
  });

  test.each([
    ["awaiting summary", awaitingSummary],
    ["submitted", submitted],
  ])("runs from the start to the stop in the state %s", (_name, record) => {
    expect(elapsedMilliseconds(record.readingSession, t0 + 90 * minutes)).toBe(20 * minutes);
  });
});

describe("a record read from storage", () => {
  const rejected = settle(submitted, startWrite, { kind: "rejected", code: "book_unknown" });

  test.each([
    ["none", none],
    ["reading", reading],
    ["awaiting summary", drafted],
    ["submitted", submitted],
    ["a rejection", rejected],
  ])("is the record that was stored, with %s", (_name, record) => {
    const stored: unknown = JSON.parse(JSON.stringify(record));

    expect(parseRecord(stored, accountId)).toEqual(record);
  });

  test("is a submitted reading session that was not left when the stored one has no mark", () => {
    const stored: unknown = JSON.parse(JSON.stringify(submitted));
    Reflect.deleteProperty((stored as { readingSession: object }).readingSession, "left");

    expect(parseRecord(stored, accountId)).toEqual(submitted);
  });

  test("keeps the mark of a submitted reading session that was left", () => {
    const left = leaveSubmitted(submitted);
    const stored: unknown = JSON.parse(JSON.stringify(left));

    expect(parseRecord(stored, accountId)).toEqual(left);
  });

  test.each(["yes", null])("is absent when the mark of a submitted reading session is %j", (mark) => {
    const stored: unknown = JSON.parse(JSON.stringify(submitted));
    (stored as { readingSession: { left: unknown } }).readingSession.left = mark;

    expect(parseRecord(stored, accountId)).toBeNull();
  });

  test("is absent when another account made it", () => {
    const stored: unknown = JSON.parse(JSON.stringify(reading));

    expect(parseRecord(stored, "00000000-0000-4000-8000-00000000000c")).toBeNull();
  });

  const write: PendingWrite = startWrite;
  test.each<[string, unknown]>([
    ["nothing", null],
    ["text", "reading"],
    ["a list", []],
    ["no version", { accountId, readingSession: { kind: "none" }, outbox: [], rejections: [] }],
    ["a version that this code does not know", { ...none, version: 2 }],
    ["no reading session", { version: 1, accountId, outbox: [], rejections: [] }],
    ["an unknown state", { ...none, readingSession: { kind: "paused" } }],
    [
      "a start that is no moment",
      { ...none, readingSession: { ...reading.readingSession, startedAt: "soon" } },
    ],
    [
      "no stop after reading",
      { ...none, readingSession: { ...awaitingSummary.readingSession, stoppedAt: 5 } },
    ],
    [
      "no draft",
      { ...none, readingSession: { ...reading.readingSession, kind: "awaitingSummary", stoppedAt } },
    ],
    ["an outbox that is no list", { ...none, outbox: {} }],
    ["an unknown write", { ...none, outbox: [{ ...write, kind: "pause" }] }],
    ["a write without its moment", { ...none, outbox: [{ kind: "stop", readingSessionId: first }] }],
    ["rejections that are no list", { ...none, rejections: {} }],
  ])("is absent when it holds %s", (_name, stored) => {
    expect(parseRecord(stored, accountId)).toBeNull();
  });
});

describe("the moment of the last change of a stored record", () => {
  test("is stored with the record and read back with it", () => {
    const stored: unknown = JSON.parse(JSON.stringify(storedForm({ record: drafted, changedAt: t0 })));

    expect(parseStoredRecord(stored, accountId)).toEqual({ record: drafted, changedAt: t0 });
    expect(parseRecord(stored, accountId)).toEqual(drafted);
  });

  test.each<[string, unknown]>([
    ["no moment", drafted],
    ["a moment that is no number", { ...drafted, changedAt: "noon" }],
  ])("is the earliest one when the record holds %s", (_name, stored) => {
    expect(parseStoredRecord(stored, accountId)).toEqual({ record: drafted, changedAt: 0 });
  });

  test("leaves a record absent that cannot be read", () => {
    expect(parseStoredRecord({ ...none, version: 2, changedAt: t0 }, accountId)).toBeNull();
  });
});

test("a rejection that cannot be read is dropped from a stored record, and the rest stays", () => {
  const rejection = { write: startWrite, code: "book_unknown" };
  const stored = {
    ...drafted,
    rejections: [{ write: stopWrite, code: "teapot" }, rejection, { code: "book_unknown" }, "rejected"],
  };

  expect(parseRecord(stored, accountId)).toEqual({ ...drafted, rejections: [rejection] });
});

test("the key of a rejection tells the rejections of a record apart, and stays the same for the same write", () => {
  const rejections = [
    { write: startWrite, code: "book_unknown" },
    { write: stopWrite, code: "reading_session_unknown" },
    { write: summaryWrite, code: "reading_session_unknown" },
    { write: { ...summaryWrite, text: "A fox wins." }, code: "reading_session_unknown" },
  ] as const;

  const keys = rejections.map(rejectionKey);

  expect(new Set(keys).size).toBe(4);
  expect(rejectionKey({ write: { ...startWrite }, code: "book_unknown" })).toBe(keys[0]);
});
