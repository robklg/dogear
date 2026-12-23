import { describe, expect, test } from "vitest";

import {
  adopt,
  changeDraft,
  discard,
  discardRecorded,
  emptyRecord,
  endedElsewhere,
  finishedWith,
  forget,
  markScanned,
  parseStoredRecord,
  pendingWritesOf,
  readingSessionOf,
  rejectionsOf,
  resume,
  setAside,
  settle,
  startReading,
  stopReading,
  storedForm,
  submitSummary,
  unfinishedOf,
  type DeviceRecord,
} from "./device-record";

const accountId = "00000000-0000-4000-8000-00000000000a";
const first = "00000000-0000-4000-8000-000000000001";
const second = "00000000-0000-4000-8000-000000000002";
const bookId = "00000000-0000-4000-8000-00000000000b";
const startedAt = "2026-03-14T16:00:00.000Z";
const stoppedAt = "2026-03-14T16:20:00.000Z";
const minutes = 60_000;
const t0 = Date.parse(startedAt);
const text = "A fox outwits a crow.";
const noPhotos: ReadonlySet<string> = new Set();
const confirmed = { kind: "confirmed" } as const;

const none = emptyRecord(accountId);
const reading = startReading(none, first, bookId, t0);
const stopped = stopReading(reading, t0 + 20 * minutes);
const drafted = markScanned(changeDraft(stopped, text), true);
const startWrite = { kind: "start", readingSessionId: first, bookId, startedAt } as const;
const discardWrite = { kind: "discard", readingSessionId: first } as const;

function refusedStart(record: DeviceRecord): DeviceRecord {
  return settle(record, startWrite, { kind: "rejected", code: "reading_session_discarded" });
}

describe("a reading session that is set aside", () => {
  test("SCREEN-029 shows no screen, keeps its text and lets another one start", () => {
    const aside = setAside(drafted);

    expect(readingSessionOf(aside)).toEqual({ kind: "none" });
    expect(unfinishedOf(aside)).toMatchObject([{ id: first, draft: text, scanned: true }]);
    const next = startReading(aside, second, bookId, t0 + 30 * minutes);
    expect(readingSessionOf(next)).toMatchObject({ kind: "reading", id: second });
    expect(next.sessions).toHaveLength(2);
  });

  test("SCREEN-029 a reading session that runs is not set aside", () => {
    expect(setAside(reading)).toBe(reading);
    expect(setAside(none)).toBe(none);
  });

  test("SCREEN-029 its writes are still sent", () => {
    expect(pendingWritesOf(setAside(stopped)).map(({ kind }) => kind)).toEqual(["start", "stop"]);
  });

  test("SCREEN-030 going on returns to the same step", () => {
    expect(readingSessionOf(resume(setAside(drafted), first))).toEqual(readingSessionOf(drafted));
  });

  test("SCREEN-030 going on waits while another reading session is open", () => {
    const next = startReading(setAside(drafted), second, bookId, t0 + 30 * minutes);

    expect(resume(next, first)).toBe(next);
    expect(resume(none, first)).toBe(none);
  });

  test("DEVICE-001 it survives the storage, and a record from before it was kept still reads", () => {
    const aside = setAside(drafted);
    const stored: unknown = JSON.parse(JSON.stringify(storedForm({ record: aside, changedAt: 7 })));

    expect(parseStoredRecord(stored, accountId)).toEqual({ record: aside, changedAt: 7 });

    const earlier: unknown = JSON.parse(
      JSON.stringify(drafted, (key, value: unknown) => (["discards", "setAside"].includes(key) ? undefined : value)),
    );
    expect(earlier).not.toHaveProperty("discards");
    expect(parseStoredRecord(earlier, accountId)?.record).toEqual(drafted);
  });
});

describe("a reading session of another device", () => {
  const recorded = { id: first, bookId, startedAt, stoppedAt };

  test("SCREEN-030 is taken over in the state in which the core server holds it, with nothing to send", () => {
    const stoppedElsewhere = adopt(none, recorded);
    expect(readingSessionOf(stoppedElsewhere)).toEqual({
      kind: "awaitingSummary",
      id: first,
      bookId,
      startedAt,
      stoppedAt,
      draft: "",
      scanned: false,
    });
    expect(pendingWritesOf(stoppedElsewhere)).toEqual([]);

    const runs = adopt(none, { id: first, bookId, startedAt });
    expect(readingSessionOf(runs)).toEqual({ kind: "reading", id: first, bookId, startedAt });
    expect(pendingWritesOf(runs)).toEqual([]);
  });

  test("SCREEN-030 does not replace the one that the device holds, nor one that was discarded", () => {
    const aside = setAside(drafted);
    expect(readingSessionOf(adopt(aside, recorded))).toMatchObject({ draft: text });

    const discarded = discard(aside, first);
    expect(adopt(discarded, recorded)).toBe(discarded);
  });
});

describe("discarding", () => {
  test("DEVICE-011 is sent until the core server answers, also for a start that was never sent", () => {
    const discarded = discard(setAside(drafted), first);

    expect(discarded.sessions).toEqual([]);
    expect(pendingWritesOf(discarded)).toEqual([discardWrite]);
    expect(settle(discarded, discardWrite, confirmed)).toEqual(none);
    expect(settle(discarded, discardWrite, { kind: "rejected", code: "reading_session_completed" })).toEqual(none);
  });

  test("DEVICE-011 is kept across a reload", () => {
    const discarded = discard(drafted, first);
    const stored: unknown = JSON.parse(JSON.stringify(storedForm({ record: discarded, changedAt: 1 })));

    expect(parseStoredRecord(stored, accountId)?.record).toEqual(discarded);
  });

  test("DEVICE-011 a reading session of another device is discarded without holding it", () => {
    const discarded = discardRecorded(none, first);

    expect(pendingWritesOf(discarded)).toEqual([discardWrite]);
    expect(discardRecorded(discarded, first)).toBe(discarded);
  });

  test("DEVICE-011 the copy of a reading session that the core server saved in another way deletes nothing there", () => {
    const conflict = settle(drafted, startWrite, { kind: "rejected", code: "reading_session_conflict" });

    expect(discard(conflict, first)).toEqual(none);
  });

  test("forgetting is no discard", () => {
    expect(forget(drafted, first)).toEqual(none);
  });
});

describe("a reading session that ended on another device", () => {
  test("DEVICE-012 is forgotten without a message when the device holds nothing of the reader", () => {
    const ended = refusedStart(setAside(stopped));

    expect(finishedWith(ended, noPhotos)).toEqual([first]);
    expect(rejectionsOf(ended)).toEqual([]);
    expect(unfinishedOf(ended)).toEqual([]);
  });

  test("DEVICE-012 waits for its photos, and stays with a text or a summary", () => {
    expect(finishedWith(refusedStart(setAside(stopped)), new Set([first]))).toEqual([]);
    for (const record of [setAside(drafted), submitSummary(drafted, t0 + 25 * minutes)]) {
      const ended = refusedStart(record);
      expect(finishedWith(ended, noPhotos)).toEqual([]);
      expect(rejectionsOf(ended)).toMatchObject([{ code: "reading_session_discarded" }]);
      expect(unfinishedOf(ended)).toEqual([]);
    }
  });

  test("DEVICE-012 one that was handed in elsewhere ends too, unless it was handed in here", () => {
    const sent = settle(
      settle(setAside(stopped), startWrite, confirmed),
      { kind: "stop", readingSessionId: first, stoppedAt },
      confirmed,
    );

    const ended = endedElsewhere(sent, first);
    expect(finishedWith(ended, noPhotos)).toEqual([first]);
    expect(pendingWritesOf(ended)).toEqual([]);

    const written = submitSummary(changeDraft(resume(sent, first), text), t0 + 25 * minutes);
    expect(endedElsewhere(written, first)).toBe(written);
  });
});
