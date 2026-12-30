// A summary that a reader skipped, as the record of the device holds it.
import { describe, expect, test } from "vitest";

import {
  adopt,
  answerQuestion,
  changeDraft,
  completePages,
  emptyRecord,
  endSkip,
  finishedWith,
  forget,
  leaveSubmitted,
  openSkipped,
  parseStoredRecord,
  pendingWritesOf,
  readOn,
  readingSessionOf,
  resume,
  setAside,
  settle,
  skipSummary,
  startReading,
  stateReadingTime,
  stopReading,
  storedForm,
  submitSummary,
  type DeviceRecord,
  type PendingWrite,
} from "./device-record";
import { knownLanguage } from "../mock/language";
import type { RejectionCode } from "./ports";

const accountId = "00000000-0000-4000-8000-00000000000a";
const first = "00000000-0000-4000-8000-000000000001";
const second = "00000000-0000-4000-8000-000000000002";
const third = "00000000-0000-4000-8000-000000000003";
const bookId = "00000000-0000-4000-8000-00000000000b";
const otherBook = "00000000-0000-4000-8000-00000000000c";
const question = "00000000-0000-4000-9000-000000000001";
const english = knownLanguage("en");
const minutes = 60_000;
const t0 = Date.parse("2026-03-14T16:00:00.000Z");
const text = "A fox outwits a crow.";

const none = emptyRecord(accountId);
const stopped = stopReading(startReading(none, first, bookId, t0), t0 + 20 * minutes);
const skipped = skipSummary(changeDraft(stopped, "A fox"), t0 + 25 * minutes);

function confirmAll(record: DeviceRecord): DeviceRecord {
  const [next] = pendingWritesOf(record);
  return next === undefined ? record : confirmAll(settle(record, next, { kind: "confirmed" }));
}

/** The first write that is still to send. */
function nextOf(record: DeviceRecord): PendingWrite {
  const [next] = pendingWritesOf(record);
  if (next === undefined) {
    throw new Error("Nothing is to send.");
  }
  return next;
}

/** The start and the stop, which the core server confirmed: the hand-in is the next write. */
function confirmFacts(record: DeviceRecord): DeviceRecord {
  return [0, 1].reduce((current) => settle(current, nextOf(current), { kind: "confirmed" }), record);
}

function refuse(record: DeviceRecord, code: RejectionCode): DeviceRecord {
  const [next] = pendingWritesOf(record);
  return next === undefined ? record : settle(record, next, { kind: "rejected", code });
}

function heldOf(record: DeviceRecord, id = first) {
  return record.sessions.find((session) => session.id === id);
}

function kinds(record: DeviceRecord): PendingWrite["kind"][] {
  return pendingWritesOf(record).map((write) => write.kind);
}

/** The skipped reading session, confirmed, after the reader left its screen. */
const done = leaveSubmitted(confirmAll(skipped));

describe("SCREEN-106 SCREEN-107 the record of a skipped summary", () => {
  test("SCREEN-106 a skip hands in without a summary and keeps the typed text", () => {
    expect(readingSessionOf(skipped)).toMatchObject({ kind: "submitted", summary: "", draft: "A fox", left: false });
    expect(heldOf(skipped)).toMatchObject({ skipped: true, draft: "A fox", summary: { text: "" } });
    expect(pendingWritesOf(skipped).at(-1)).toMatchObject({ kind: "summary", text: "" });
  });

  test("SCREEN-107 a reading session without the mark shows no draft once it is submitted", () => {
    const handedIn = submitSummary(stopped, t0 + 25 * minutes, true);
    expect(readingSessionOf(handedIn)).not.toHaveProperty("draft");
    expect(heldOf(handedIn)).not.toHaveProperty("skipped");
  });

  test("SCREEN-107 the typed text and the mark are read back from the storage", () => {
    const stored: unknown = JSON.parse(JSON.stringify(storedForm({ record: skipped, changedAt: 1 })));
    expect(parseStoredRecord(stored, accountId)?.record).toEqual(skipped);
  });

  test.each([false, "yes", 1])("SCREEN-107 a stored mark of %s counts as none and costs no reading session", (mark) => {
    const form = storedForm({ record: skipped, changedAt: 1 });
    const stored: unknown = JSON.parse(
      JSON.stringify({ ...form, sessions: form.sessions.map((session) => ({ ...session, skipped: mark })) }),
    );
    const record = parseStoredRecord(stored, accountId)?.record;
    expect(record?.sessions).toHaveLength(1);
    expect(heldOf(record ?? none)).not.toHaveProperty("skipped");
  });

  test("SCREEN-107 the device keeps it, confirmed and not shown, while the mark holds", () => {
    const later = startReading(done, second, otherBook, t0 + 30 * minutes);
    expect(finishedWith(later, new Set())).toEqual([]);
    const answered = answerQuestion(later, first, question, 0);
    expect(finishedWith(answered, new Set())).toEqual([first]);
  });

  test("SCREEN-107 openSkipped shows it, and leaves whether it was left", () => {
    const other = leaveSubmitted(
      submitSummary(
        changeDraft(stopReading(startReading(done, second, otherBook, t0 + 30 * minutes), t0 + 50 * minutes), text),
        t0 + 51 * minutes,
      ),
    );
    const open = openSkipped(other, first);
    expect(open.shownId).toBe(first);
    expect(readingSessionOf(open)).toMatchObject({ id: first, kind: "submitted", left: true, draft: "A fox" });
  });

  test("SCREEN-107 openSkipped changes nothing while another reading session is open, or without the mark", () => {
    const reading = startReading(done, second, otherBook, t0 + 30 * minutes);
    expect(openSkipped(reading, first)).toBe(reading);
    const ended = answerQuestion(done, first, question, 0);
    expect(openSkipped(ended, first)).toBe(ended);
    expect(openSkipped(done, third)).toBe(done);
  });

  test("SCREEN-107 SCREEN-009 the draft of a marked reading session changes", () => {
    const changed = changeDraft(skipped, "A crow");
    expect(heldOf(changed)).toMatchObject({ draft: "A crow" });
  });

  test("SCREEN-107 a summary takes the place of the empty one, and ends the mark", () => {
    const later = submitSummary(openSkipped(changeDraft(confirmAll(skipped), text), first), t0 + 40 * minutes);
    expect(heldOf(later)).toMatchObject({ draft: "", left: false, confirmed: "stop", summary: { text } });
    expect(heldOf(later)).not.toHaveProperty("skipped");
    expect(kinds(later)).toEqual(["summary"]);
  });

  test("SCREEN-107 offline, one write reaches the core server, with the summary", () => {
    const later = submitSummary(changeDraft(skipped, text), t0 + 40 * minutes);
    expect(kinds(later)).toEqual(["start", "stop", "summary"]);
    expect(pendingWritesOf(later).at(-1)).toMatchObject({ text });
  });

  test("SCREEN-107 the answer to the empty hand-in that was on its way changes nothing", () => {
    const stopConfirmed = confirmFacts(skipped);
    const empty = nextOf(stopConfirmed);
    const later = submitSummary(changeDraft(stopConfirmed, text), t0 + 40 * minutes);
    const settled = settle(later, empty,{ kind: "rejected", code: "reading_session_not_awaiting_summary" });
    expect(settled).toBe(later);
    expect(pendingWritesOf(settled)).toMatchObject([{ kind: "summary", text }]);
  });

  test.each(["", " \n "])("SCREEN-026 a blank draft (%j) hands in nothing for a marked reading session", (draft) => {
    const blank = changeDraft(skipped, draft);
    expect(submitSummary(blank, t0 + 40 * minutes, true)).toBe(blank);
  });

  test("SCREEN-026 a draft that is too long is not handed in", () => {
    const long = changeDraft(skipped, "a".repeat(4001));
    expect(submitSummary(long, t0 + 40 * minutes)).toBe(long);
  });

  test("SCREEN-107 the first answer ends the mark and drops the typed text, in the same change", () => {
    const answered = answerQuestion(skipped, first, question, 0);
    expect(heldOf(answered)).toMatchObject({ draft: "" });
    expect(heldOf(answered)).not.toHaveProperty("skipped");
    expect(answered.answers).toHaveLength(1);
  });

  test("SCREEN-107 an answer of another reading session ends nothing", () => {
    expect(heldOf(answerQuestion(skipped, second, question, 0))).toMatchObject({ skipped: true, draft: "A fox" });
  });

  test("SCREEN-107 an answer known from elsewhere ends the mark only without typed text", () => {
    expect(endSkip(skipped, first)).toBe(skipped);
    const blank = endSkip(changeDraft(skipped, " "), first);
    expect(heldOf(blank)).not.toHaveProperty("skipped");
    expect(heldOf(blank)).toMatchObject({ draft: "" });
  });

  test("SCREEN-107 the deletion of the book leaves nothing", () => {
    expect(forget(done, first).sessions).toEqual([]);
  });

  test.each([
    ["a resumed", (record: DeviceRecord) => resume(record, second)],
    [
      "a taken-over",
      (record: DeviceRecord) =>
        adopt(record, { id: third, bookId: otherBook, startedAt: "2026-03-14T17:00:00.000Z" }),
    ],
    [
      "a read-on",
      (record: DeviceRecord) => readOn(resume(record, second), second, t0 + 90 * minutes),
    ],
  ] as const)("SCREEN-107 %s reading session does not end the way back", (_, change) => {
    const aside = setAside(stopReading(startReading(done, second, otherBook, t0 + 30 * minutes), t0 + 50 * minutes));
    const changed = change(aside);
    expect(changed).not.toBe(aside);
    expect(heldOf(changed)).toMatchObject({ skipped: true, draft: "A fox" });
    expect(finishedWith(changed, new Set())).not.toContain(first);
  });
});

/** The pages are told, and an answer and a stated reading time wait. */
function withAfterHandIn(record: DeviceRecord): DeviceRecord {
  return stateReadingTime(answerQuestion(completePages(record, new Set(), english), first, question, 0), first, 5);
}

describe("DEVICE-014 SCREEN-107 what follows a refused later summary", () => {
  // The core server refuses the summary, the stop is repeated, and the summary is refused again for good.
  function refusedSummary(record: DeviceRecord, code: RejectionCode): DeviceRecord {
    const again = refuse(record, "reading_session_not_awaiting_summary");
    return refuse(refuse(again, "reading_session_not_reading"), code);
  }

  const written = submitSummary(changeDraft(confirmAll(skipped), text), t0 + 40 * minutes);

  test("DEVICE-014 the answers, the stated time and the pages reach the core server without a discard", () => {
    const refused = withAfterHandIn(refusedSummary(written, "reading_session_not_awaiting_summary"));
    expect(heldOf(refused)?.refusal).toMatchObject({ code: "reading_session_not_awaiting_summary", final: true });
    expect(kinds(refused)).toEqual(["pagesComplete", "answer", "readingTime"]);
    expect(heldOf(refused)).toMatchObject({ summary: { text } });
  });

  test("DEVICE-014 the same for a summary that was never skipped, where another device handed one in", () => {
    const handedIn = submitSummary(changeDraft(stopped, text), t0 + 40 * minutes);
    const refused = withAfterHandIn(refusedSummary(confirmFacts(handedIn), "reading_session_not_awaiting_summary"));
    expect(kinds(refused)).toEqual(["pagesComplete", "answer", "readingTime"]);
  });

  test("DEVICE-014 after another final refusal of a hand-in they are held back", () => {
    const refused = withAfterHandIn(refuse(confirmFacts(skipped), "request_malformed"));
    expect(heldOf(refused)?.refusal?.final).toBe(true);
    expect(kinds(refused)).toEqual([]);
  });
});
