import { describe, expect, test } from "vitest";

import {
  changeDraft,
  emptyRecord,
  pendingWritesOf,
  readingSessionOf,
  startReading,
  stopReading,
  submitSummary,
  type DeviceRecord,
} from "./device-record";
import { parseVersion1, withVersion1 } from "./device-record-v1";

const accountId = "00000000-0000-4000-8000-00000000000a";
const first = "00000000-0000-4000-8000-000000000001";
const second = "00000000-0000-4000-8000-000000000002";
const bookId = "00000000-0000-4000-8000-00000000000b";
const startedAt = "2026-03-14T16:00:00.000Z";
const stoppedAt = "2026-03-14T16:20:00.000Z";
const writtenAt = "2026-03-14T16:25:00.000Z";
const t0 = Date.parse(startedAt);
const text = "A fox outwits a crow.";

const start = { kind: "start", readingSessionId: first, bookId, startedAt };
const stop = { kind: "stop", readingSessionId: first, stoppedAt };
const summary = { kind: "summary", readingSessionId: first, text, writtenAt };
const finish = { kind: "finish", bookId, finishedAt: writtenAt };

const reading = { kind: "reading", id: first, bookId, startedAt };
const awaiting = { ...reading, kind: "awaitingSummary", stoppedAt, draft: "A fox", scanned: false };
const submitted = { ...reading, kind: "submitted", stoppedAt, summary: text, left: false };

interface Version1 {
  readonly readingSession?: unknown;
  readonly outbox?: unknown;
  readonly rejections?: unknown;
  readonly changedAt?: number;
}

function stored(content: Version1): unknown {
  return { version: 1, accountId, readingSession: { kind: "none" }, outbox: [], rejections: [], ...content };
}

function taken(content: Version1): DeviceRecord {
  return parseVersion1(stored(content), accountId)?.record ?? emptyRecord("unreadable");
}

describe("DEVICE-001 a record of version 1", () => {
  test.each<[string, Version1, unknown, readonly unknown[]]>([
    ["nothing", {}, { kind: "none" }, []],
    ["a running reading session", { readingSession: reading }, reading, []],
    ["a start that waits", { readingSession: reading, outbox: [start] }, reading, [start]],
    ["a stopped reading session", { readingSession: awaiting, outbox: [stop] }, awaiting, [stop]],
    ["all writes that wait", { readingSession: submitted, outbox: [start, stop, summary] }, submitted, [start, stop, summary]],
    ["a confirmed summary", { readingSession: submitted }, submitted, []],
    ["a finished book", { outbox: [finish] }, { kind: "none" }, [finish]],
  ])("keeps %s", (_name, content, session, writes) => {
    const record = taken(content);

    expect(readingSessionOf(record)).toEqual(session);
    expect(pendingWritesOf(record)).toEqual(writes);
  });

  test("keeps the writes of a reading session that another one replaced", () => {
    const next = { ...reading, id: second };
    const record = taken({ readingSession: next, outbox: [stop, summary] });

    expect(readingSessionOf(record)).toEqual(next);
    expect(pendingWritesOf(record)).toEqual([stop, summary]);
    // Version 1 had dropped the book and the start, once they were confirmed.
    expect(record.sessions[0]).toMatchObject({ id: first, bookId: null, startedAt: null, confirmed: "start" });
  });

  test("DEVICE-007 sends refused writes once more, with the facts that they held", () => {
    const rejections = [
      { write: start, code: "book_unknown" },
      { write: stop, code: "reading_session_unknown" },
      { write: summary, code: "a_code_of_another_build" },
    ];

    expect(pendingWritesOf(taken({ readingSession: { ...reading, id: second }, rejections }))).toEqual([
      start,
      stop,
      summary,
    ]);
  });

  test("keeps the draft of a refused summary, and sends the refused text no more", () => {
    const record = taken({ readingSession: awaiting, rejections: [{ write: summary, code: "summary_too_long" }] });

    expect(readingSessionOf(record)).toEqual(awaiting);
    expect(pendingWritesOf(record)).toEqual([]);
  });

  test("brings back no reading session that a refused start had ended", () => {
    expect(taken({ rejections: [{ write: start, code: "book_unknown" }] }).sessions).toEqual([]);
  });

  test("fills in the marks that an earlier build did not keep", () => {
    // As the storage holds them: without the key.
    const withoutScanned: unknown = JSON.parse(JSON.stringify({ ...awaiting, scanned: undefined }));
    const withoutLeft: unknown = JSON.parse(JSON.stringify({ ...submitted, left: undefined }));

    expect(readingSessionOf(taken({ readingSession: withoutScanned }))).toEqual({ ...awaiting, scanned: true });
    expect(readingSessionOf(taken({ readingSession: withoutLeft }))).toEqual(submitted);
  });

  test.each<[string, unknown]>([
    ["nothing", null],
    ["another version", { ...(stored({}) as object), version: 3 }],
    ["another account", { ...(stored({}) as object), accountId: second }],
    ["no reading session", stored({ readingSession: undefined })],
    ["an unknown state", stored({ readingSession: { ...reading, kind: "paused" } })],
    ["a start that is no moment", stored({ readingSession: { ...reading, startedAt: "soon" } })],
    ["no stop after reading", stored({ readingSession: { ...awaiting, stoppedAt: 5 } })],
    ["no draft", stored({ readingSession: { ...awaiting, draft: undefined } })],
    ["a mark that is none", stored({ readingSession: { ...submitted, left: "yes" } })],
    ["an outbox that is no list", stored({ outbox: {} })],
    ["an unknown write", stored({ outbox: [{ ...start, kind: "pause" }] })],
    ["a write without its moment", stored({ outbox: [{ kind: "stop", readingSessionId: first }] })],
    ["rejections that are no list", stored({ rejections: {} })],
  ])("is absent when it holds %s", (_name, value) => {
    expect(parseVersion1(value, accountId)).toBeNull();
  });
});

describe("DEVICE-001 a record that a tab of the earlier build stored again", () => {
  const current = { record: startReading(emptyRecord(accountId), first, bookId, t0), changedAt: t0 };

  function merged(record: DeviceRecord, content: Version1): DeviceRecord {
    const version1 = parseVersion1(stored({ changedAt: t0 + 1, ...content }), accountId);
    return version1 === null ? record : withVersion1({ record, changedAt: t0 }, version1).record;
  }

  test("adds the reading session that the device does not hold, and shows it", () => {
    const next = { ...reading, id: second };
    const record = merged(emptyRecord(accountId), { readingSession: next, outbox: [{ ...start, readingSessionId: second }] });

    expect(readingSessionOf(record)).toEqual(next);
    expect(pendingWritesOf(record)).toEqual([{ ...start, readingSessionId: second }]);
  });

  test("takes over the reading session in which the reader came further", () => {
    expect(readingSessionOf(merged(current.record, { readingSession: awaiting }))).toEqual(awaiting);
  });

  test("keeps the book and the time of a reading session of which only the summary is told", () => {
    const stopped = stopReading(current.record, Date.parse(stoppedAt));

    const [session] = merged(stopped, { outbox: [summary] }).sessions;

    expect(session).toMatchObject({ bookId, startedAt: reading.startedAt, stoppedAt, summary: { text: summary.text } });
  });

  test("loses the character that the core server refuses in every text", () => {
    const draft = merged(emptyRecord(accountId), { readingSession: { ...awaiting, draft: "A\u0000 fox" } });
    const [handedIn] = merged(emptyRecord(accountId), { outbox: [{ ...summary, text: "A\u0000 fox" }] }).sessions;

    expect(readingSessionOf(draft)).toMatchObject({ draft: "A fox" });
    expect(handedIn?.summary?.text).toBe("A fox");
  });

  test("does not set back a reading session that came further here", () => {
    const stopped = changeDraft(stopReading(current.record, Date.parse(stoppedAt)), text);
    const handedIn = submitSummary(stopped, Date.parse(writtenAt));

    expect(merged(handedIn, { readingSession: awaiting })).toEqual(handedIn);
    expect(merged(handedIn, { readingSession: submitted })).toEqual(handedIn);
  });

  test("keeps the later of two drafts", () => {
    const stopped = changeDraft(stopReading(current.record, Date.parse(stoppedAt)), text);

    expect(readingSessionOf(merged(stopped, { readingSession: awaiting }))).toMatchObject({ draft: "A fox" });
    expect(readingSessionOf(merged(stopped, { readingSession: awaiting, changedAt: t0 - 1 }))).toMatchObject({ draft: text });
  });

  test("two open reading sessions follow each other, and none is lost", () => {
    const both = merged(current.record, { readingSession: { ...awaiting, id: second } });
    expect(readingSessionOf(both)).toMatchObject({ id: first });

    const stopped = changeDraft(stopReading(both, Date.parse(stoppedAt)), text);
    const handedIn = submitSummary(stopped, Date.parse(writtenAt));
    const left = { ...handedIn, sessions: handedIn.sessions.map((session) => ({ ...session, left: true })) };

    expect(readingSessionOf(left)).toMatchObject({ id: second, kind: "awaitingSummary" });
  });
});
