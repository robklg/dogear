import { describe, expect, test } from "vitest";

import {
  adopt,
  canPause,
  canReadOn,
  changeDraft,
  changeWords,
  elapsedMilliseconds,
  emptyRecord,
  endedElsewhere,
  forget,
  lacksTime,
  markScanned,
  markWordsDone,
  MOST_INTERVALS,
  parseStoredRecord,
  pauseReading,
  pendingWritesOf,
  readingSessionOf,
  readOn,
  resume,
  sendAgain,
  setAside,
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
import { takeFaults } from "./faults";
import type { RejectionCode } from "./ports";

const accountId = "00000000-0000-4000-8000-00000000000a";
const id = "00000000-0000-4000-8000-000000000001";
const bookId = "00000000-0000-4000-8000-00000000000b";
const minute = 60_000;
const t0 = Date.parse("2026-03-14T16:00:00.000Z");
const at = (minutes: number): string => new Date(t0 + minutes * minute).toISOString();
const confirmed: Settlement = { kind: "confirmed" };
const refused = (code: RejectionCode): Settlement => ({ kind: "rejected", code });

const reading = startReading(emptyRecord(accountId), id, bookId, t0, ["vocabulary"]);
const paused = pauseReading(reading, t0 + 10 * minute);
const readingOn = readOn(paused, id, t0 + 70 * minute);
const stopped = stopReading(readingOn, t0 + 75 * minute);
const intervals = [
  { startedAt: at(0), stoppedAt: at(10) },
  { startedAt: at(70), stoppedAt: at(75) },
];

const held = (record: DeviceRecord) => {
  const session = record.sessions.find((other) => other.id === id);
  if (session === undefined) {
    throw new Error("The record holds no reading session.");
  }
  return session;
};
const kinds = (record: DeviceRecord): string[] => pendingWritesOf(record).map((write) => write.kind);
const elapsed = (record: DeviceRecord, minutes: number): number =>
  elapsedMilliseconds(readingSessionOf(record), t0 + minutes * minute) / minute;

/** Confirm the writes one after the other until none is left. */
function sent(record: DeviceRecord): DeviceRecord {
  let current = record;
  for (let next = pendingWritesOf(current)[0]; next !== undefined; next = pendingWritesOf(current)[0]) {
    current = settle(current, next, confirmed);
  }
  return current;
}

function nextWrite(record: DeviceRecord): PendingWrite {
  const [next] = pendingWritesOf(record);
  if (next === undefined) {
    throw new Error("Nothing is to send.");
  }
  return next;
}

/** A record as a reload reads it. */
function reloaded(record: DeviceRecord): DeviceRecord | undefined {
  const stored: unknown = JSON.parse(JSON.stringify(storedForm({ record, changedAt: t0 })));
  return parseStoredRecord(stored, accountId)?.record;
}

describe("DEVICE-001 a pause and reading on are stored", () => {
  test.each([paused, readingOn, stopped, setAside(paused), sent(stopped)])(
    "DEVICE-001 a reload reads the record as it was stored",
    (record) => {
      expect(reloaded(record)).toEqual(record);
    },
  );

  test("DEVICE-001 a record of the previous version opens with its time", () => {
    const earlier = sent(stopReading(reading, t0 + 20 * minute));

    const opened = reloaded(earlier);

    expect(opened && elapsed(opened, 90)).toBe(20);
    expect(opened && pendingWritesOf(opened)).toEqual([]);
  });

  test.each([
    { pauses: "yes" },
    { pauses: [{ stoppedAt: at(1) }] },
    { paused: "yes" },
    { confirmedMoments: -1 },
  ])("FAULT-001 a stored %o cannot be read", (broken) => {
    const stored = storedForm({ record: paused, changedAt: t0 });
    const sessions = stored.sessions.map((session) => ({ ...session, ...broken }));

    expect(parseStoredRecord(JSON.parse(JSON.stringify({ ...stored, sessions })), accountId)).toBeNull();
    takeFaults();
  });
});

describe("DEVICE-002 the elapsed time is the sum of the reading intervals", () => {
  test("DEVICE-002 it stands while paused, however long, and runs on from there", () => {
    expect(readingSessionOf(paused).kind).toBe("paused");
    expect([elapsed(paused, 10), elapsed(paused, 600)]).toEqual([10, 10]);
    expect(readingSessionOf(readingOn).kind).toBe("reading");
    expect(elapsed(readingOn, 73)).toBe(13);
    expect(elapsed(stopped, 600)).toBe(15);
  });

  test("DEVICE-002 a clock that was set back makes no negative interval", () => {
    const early = pauseReading(reading, t0 - 5 * minute);
    const again = readOn(early, id, t0 - 10 * minute);
    const stop = stopReading(again, t0 - 20 * minute);

    expect(elapsed(stop, 0)).toBe(0);
    expect(held(stop).pauses).toEqual([{ stoppedAt: at(0), resumedAt: at(0) }]);
    expect(held(stop).stoppedAt).toBe(at(0));
  });

  test("SCREEN-092 stop from paused keeps the stop and leaves the reading screen", () => {
    const left = stopReading(paused, t0 + 30 * minute);

    expect(readingSessionOf(left)).toMatchObject({ kind: "awaitingSummary", stoppedAt: at(10) });
    expect(pendingWritesOf(left)).toEqual(pendingWritesOf(paused));
  });

  test("a transition changes nothing in another state", () => {
    expect(pauseReading(paused, t0)).toBe(paused);
    expect(readOn(readingOn, id, t0)).toBe(readingOn);
    expect(readOn(paused, "another", t0)).toBe(paused);
  });

  test("SCREEN-029 SCREEN-030 a paused reading session that is finished later opens paused", () => {
    const aside = setAside(paused);

    expect(readingSessionOf(aside).kind).toBe("none");
    expect(readingSessionOf(resume(aside, id)).kind).toBe("paused");
  });
});

describe("DEVICE-003 the writes of a paused reading session", () => {
  test("DEVICE-003 without a pause the writes are start, stop and summary", () => {
    const handedIn = submitSummary(
      changeDraft(stopReading(reading, t0 + 10 * minute), "A fox."),
      t0 + 11 * minute,
    );

    expect(kinds(handedIn)).toEqual(["start", "stop", "summary"]);
    expect(pendingWritesOf(handedIn).at(-1)).not.toHaveProperty("intervals");
    // A pause without reading on is no second interval.
    expect(kinds(paused)).toEqual(["start", "stop"]);
  });

  test("DEVICE-003 ten pauses without a connection give one write of the whole list", () => {
    let record = reading;
    for (let nth = 0; nth < 10; nth += 1) {
      record = readOn(pauseReading(record, t0 + (2 * nth + 1) * minute), id, t0 + (2 * nth + 2) * minute);
    }

    expect(kinds(record)).toEqual(["start", "timer"]);
    expect(pendingWritesOf(record)[1]).toHaveProperty("intervals.length", 11);
  });

  test("DEVICE-003 a pause while a timer is in flight sends a second one", () => {
    const started = settle(readingOn, nextWrite(readingOn), confirmed);
    const inFlight = nextWrite(started);
    const pausedAgain = pauseReading(started, t0 + 80 * minute);

    const answered = settle(pausedAgain, inFlight, confirmed);

    expect(pendingWritesOf(answered)).toEqual([
      { kind: "timer", readingSessionId: id, intervals: [intervals[0], { startedAt: at(70), stoppedAt: at(80) }] },
    ]);
    expect(pendingWritesOf(sent(answered))).toEqual([]);
  });

  test("DEVICE-003 the hand-in follows the timer and carries the intervals", () => {
    const handedIn = submitSummary(changeDraft(stopped, "A fox."), t0 + 80 * minute);

    expect(kinds(handedIn)).toEqual(["start", "timer", "summary"]);
    expect(pendingWritesOf(handedIn)[2]).toMatchObject({ intervals });
    expect(pendingWritesOf(sent(handedIn))).toEqual([]);
  });

  test("DEVICE-003 a refused timer is kept for the reader and sent again whole", () => {
    const started = settle(stopped, nextWrite(stopped), confirmed);

    const kept = settle(started, nextWrite(started), refused("reading_intervals_out_of_order"));

    expect(pendingWritesOf(kept)).toEqual([]);
    expect(held(kept).refusal).toMatchObject({ step: "stop", code: "reading_intervals_out_of_order" });
    expect(kinds(tryAgain(kept, id))).toEqual(["start", "timer"]);
  });

  test("DEVICE-003 a timer of a reading session that is handed in needs nothing more", () => {
    const started = settle(stopped, nextWrite(stopped), confirmed);

    const done = settle(started, nextWrite(started), refused("reading_session_completed"));

    expect(pendingWritesOf(done)).toEqual([]);
    expect(held(done).refusal).toBeNull();
  });
});

describe("DEVICE-006 what the core server lacks", () => {
  const all = sent(stopped);
  const summed = sent(submitSummary(changeDraft(stopped, "A fox."), t0 + 80 * minute));
  const answerOf = (...given: typeof intervals) => ({
    ...(given.length === 0 ? {} : { stoppedAt: given.at(-1)?.stoppedAt ?? at(0) }),
    ...(given.length > 1 ? { intervals: given } : {}),
  });

  test("DEVICE-006 an answer without an ended interval lacks time, one with all of them none", () => {
    expect(lacksTime(held(all), {})).toBe(true);
    expect(lacksTime(held(all), { intervals })).toBe(false);
    expect(lacksTime(held(summed), { intervals })).toBe(false);
  });

  test("DEVICE-006 an answer that lacks only the second interval lacks time", () => {
    expect(lacksTime(held(all), answerOf({ startedAt: at(0), stoppedAt: at(10) }))).toBe(true);
  });

  test("DEVICE-006 an interval that the union made longer is no loss", () => {
    expect(lacksTime(held(all), answerOf({ startedAt: at(0), stoppedAt: at(90) }))).toBe(false);
  });

  test("DEVICE-006 a running interval is never judged, nor one that was not confirmed", () => {
    const running = sent(readingOn);

    expect(lacksTime(held(running), { intervals: [{ startedAt: at(0), stoppedAt: at(10) }] })).toBe(false);
    expect(lacksTime(held(stopped), {})).toBe(false);
  });

  test("DEVICE-006 without a pause a stop at another moment is no loss", () => {
    const plain = sent(stopReading(reading, t0 + 10 * minute));

    expect(lacksTime(held(plain), { stoppedAt: at(3) })).toBe(false);
    expect(lacksTime(held(plain), {})).toBe(true);
  });

  test.each(["reading_session_unknown", "reading_session_not_stopped"] as const)(
    "DEVICE-006 after %s the start and the whole list are sent again, also while the reader reads on",
    (code) => {
      const running = sent(readingOn);

      const again = sendAgain(running, id, code === "reading_session_unknown" ? "start" : "stop", code);

      expect(kinds(again)).toEqual(code === "reading_session_unknown" ? ["start", "timer"] : ["timer"]);
      expect(held(again).refusal).toBeNull();
    },
  );
});

describe("DEVICE-012 a paused reading session that ended elsewhere", () => {
  test("DEVICE-012 it sends nothing more", () => {
    const ended = endedElsewhere(paused, id);

    expect(pendingWritesOf(ended)).toEqual([]);
    expect(forget(ended, id).sessions).toEqual([]);
  });
});

describe("DEVICE-024 reading on keeps the work", () => {
  test("DEVICE-024 draft and words stay, and the next stop shows the photos", () => {
    const worked = changeDraft(
      markScanned(
        markWordsDone(
          changeWords(markScanned(stopReading(reading, t0 + 10 * minute), true), () => ({
            words: [{ text: "beak", way: "typed" }],
            leftOut: ["fox"],
          })),
          true,
        ),
        true,
      ),
      "A fox.",
    );

    const again = readOn(worked, id, t0 + 20 * minute);
    const next = stopReading(again, t0 + 25 * minute);

    expect(readingSessionOf(again).kind).toBe("reading");
    expect(readingSessionOf(next)).toMatchObject({
      kind: "awaitingSummary",
      scanned: false,
      draft: "A fox.",
      words: [{ text: "beak", way: "typed" }],
      wordsLeftOut: ["fox"],
    });
    expect(readingSessionOf(next)).not.toHaveProperty("wordsDone");
  });
});

describe("the reading session of another device", () => {
  const recorded = { id, bookId, startedAt: at(0) };

  test("it is taken over with its intervals, and nothing is sent", () => {
    const taken = adopt(emptyRecord(accountId), { ...recorded, stoppedAt: at(75), intervals });

    expect(readingSessionOf(taken)).toMatchObject({ kind: "awaitingSummary", stoppedAt: at(75) });
    expect(elapsed(taken, 600)).toBe(15);
    expect(pendingWritesOf(taken)).toEqual([]);
  });

  test("one that is read on elsewhere runs here, and its stop sends the list", () => {
    const running = [{ startedAt: at(0), stoppedAt: at(10) }, { startedAt: at(70) }];

    const taken = adopt(emptyRecord(accountId), { ...recorded, intervals: running });

    expect(elapsed(taken, 73)).toBe(13);
    expect(pendingWritesOf(taken)).toEqual([]);
    expect(pendingWritesOf(stopReading(taken, t0 + 75 * minute))).toEqual([
      { kind: "timer", readingSessionId: id, intervals },
    ]);
  });
});

test("at the bound of 1000 intervals the reader can neither pause nor read on", () => {
  const pauses = Array.from({ length: MOST_INTERVALS - 1 }, () => ({ stoppedAt: at(0), resumedAt: at(0) }));
  const full = { ...reading, sessions: reading.sessions.map((session) => ({ ...session, pauses })) };

  expect(canPause(readingSessionOf(full))).toBe(false);
  expect(pauseReading(full, t0)).toBe(full);
  const done = stopReading(full, t0);
  expect(canReadOn(readingSessionOf(done))).toBe(false);
  expect(readOn(done, id, t0)).toBe(done);
  expect(canPause(readingSessionOf(reading))).toBe(true);
  expect(canReadOn(readingSessionOf(paused))).toBe(true);
});
