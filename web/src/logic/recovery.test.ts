import { expect, test } from "vitest";

import { codesOfOperation, type SessionOperation } from "./ports";
import { recoveryOf, type Recovery } from "./recovery";

const table: Readonly<Record<SessionOperation, Readonly<Record<string, Recovery>>>> = {
  startReadingSession: {
    request_malformed: "keep",
    book_unknown: "wait",
    book_not_owned: "keep",
    reading_session_conflict: "keep",
    reading_session_discarded: "keep",
  },
  discardReadingSession: {
    request_malformed: "done",
    reading_session_unknown: "done",
    reading_session_completed: "done",
  },
  stopReading: {
    request_malformed: "keep",
    reading_session_unknown: "fromStart",
    reading_session_not_reading: "done",
    reading_session_stopped_before_start: "keep",
  },
  submitSummary: {
    request_malformed: "keep",
    reading_session_unknown: "fromStart",
    reading_session_not_awaiting_summary: "fromStop",
    summary_blank: "edit",
    summary_too_long: "edit",
    summary_written_before_stop: "keep",
    reading_intervals_out_of_order: "keep",
  },
  completeWithoutSummary: {
    request_malformed: "keep",
    reading_session_unknown: "fromStart",
    reading_session_not_awaiting_summary: "fromStop",
    reading_session_completed_before_stop: "keep",
    reading_intervals_out_of_order: "keep",
  },
  recordTimer: {
    request_malformed: "keep",
    reading_session_unknown: "fromStart",
    reading_session_completed: "done",
    reading_intervals_out_of_order: "keep",
  },
  finishBook: { request_malformed: "keep", book_unknown: "keep", book_not_owned: "keep" },
  scanPages: {
    request_malformed: "keep",
    reading_session_unknown: "fromStart",
    reading_session_not_stopped: "fromStop",
    scan_conflict: "keep",
    scans_too_many: "keep",
    page_photo_too_large: "keep",
    page_photo_malformed: "keep",
    page_not_recognised: "keep",
    page_reading_unavailable: "wait",
  },
  removeScan: { request_malformed: "done", reading_session_unknown: "done", scan_conflict: "done" },
  requestAssessment: {
    request_malformed: "done",
    language_malformed: "done",
    reading_session_unknown: "fromStart",
    reading_session_not_completed: "fromStop",
  },
  answerQuestion: {
    request_malformed: "done",
    reading_session_unknown: "done",
    question_unknown: "done",
    question_answered: "done",
  },
  stateReadingTime: {
    request_malformed: "done",
    reading_session_unknown: "fromStart",
    reading_session_not_completed: "fromStop",
    reading_time_too_long: "done",
  },
};

const operations: readonly SessionOperation[] = [
  "startReadingSession",
  "discardReadingSession",
  "stopReading",
  "submitSummary",
  "completeWithoutSummary",
  "finishBook",
  "scanPages",
  "removeScan",
  "requestAssessment",
  "answerQuestion",
  "recordTimer",
];

test.each(operations)("DEVICE-003 each refusal of %s has one recovery", (operation) => {
  const recoveries = Object.fromEntries(
    codesOfOperation[operation].map((code) => [code, recoveryOf(operation, code)]),
  );

  expect(recoveries).toEqual(table[operation]);
});

test("DEVICE-003 a code that does not refuse the operation settles nothing", () => {
  expect(recoveryOf("stopReading", "summary_too_long")).toBe("wait");
});
