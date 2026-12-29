// What the app does about a refusal of the core server. The rule: a request is
// repeated until the core server confirms it or refuses it with a code that is
// final for the operation. The table below says which codes are final, so a
// new code does not compile without an answer to that question.
import type { CodeOf, RejectionCode, SessionOperation } from "./ports";

export type Recovery =
  /** Repeat the same request later: the core server may accept it then. */
  | "wait"
  /** The core server lacks the reading session: send its start first, then the rest. */
  | "fromStart"
  /** The core server lacks the stop: send it first, then the rest. */
  | "fromStop"
  /** The reader can change the text and hand it in again. */
  | "edit"
  /** Repeating does not help. The device keeps the work until the reader discards it. */
  | "keep"
  /** The core server needs nothing more. */
  | "done";

type Recoveries = { readonly [Name in SessionOperation]: Readonly<Record<CodeOf<Name>, Recovery>> };

const recoveries: Recoveries = {
  startReadingSession: {
    request_malformed: "keep",
    book_unknown: "wait",
    book_not_owned: "keep",
    reading_session_conflict: "keep",
    reading_session_discarded: "keep",
  },
  // The core server holds no unfinished reading session that is left to delete.
  discardReadingSession: {
    request_malformed: "done",
    reading_session_unknown: "done",
    reading_session_completed: "done",
  },
  stopReading: {
    request_malformed: "keep",
    reading_session_unknown: "fromStart",
    // The core server is past the stop: what it recorded holds.
    reading_session_not_reading: "done",
    reading_session_stopped_before_start: "keep",
  },
  submitSummary: {
    request_malformed: "keep",
    reading_session_unknown: "fromStart",
    // It lacks the stop, or it holds another summary. The answer to the stop tells which.
    reading_session_not_awaiting_summary: "fromStop",
    summary_blank: "edit",
    summary_too_long: "edit",
    summary_written_before_stop: "keep",
    reading_intervals_out_of_order: "keep",
  },
  completeWithoutSummary: {
    request_malformed: "keep",
    reading_session_unknown: "fromStart",
    // It lacks the stop, or it holds a summary. The answer to the stop tells which.
    reading_session_not_awaiting_summary: "fromStop",
    reading_session_completed_before_stop: "keep",
    reading_intervals_out_of_order: "keep",
  },
  recordTimer: {
    request_malformed: "keep",
    reading_session_unknown: "fromStart",
    // The core server holds the reading session as handed in: what it recorded holds.
    reading_session_completed: "done",
    reading_intervals_out_of_order: "keep",
  },
  finishBook: {
    request_malformed: "keep",
    book_unknown: "keep",
    book_not_owned: "keep",
  },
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
  // A photo that the core server does not hold is removed.
  removeScan: {
    request_malformed: "done",
    reading_session_unknown: "done",
    scan_conflict: "done",
  },
  requestAssessment: {
    request_malformed: "done",
    language_malformed: "done",
    reading_session_unknown: "fromStart",
    // The core server lacks the hand-in.
    reading_session_not_completed: "fromStop",
  },
  // A core server that lacks the question has nothing to answer: its questions are made anew.
  answerQuestion: {
    request_malformed: "done",
    reading_session_unknown: "done",
    question_unknown: "done",
    question_answered: "done",
  },
  stateReadingTime: {
    request_malformed: "done",
    reading_session_unknown: "fromStart",
    // The core server lacks the hand-in.
    reading_session_not_completed: "fromStop",
    // The timer of the core server is shorter, so what it counts holds.
    reading_time_too_long: "done",
  },
};

export function recoveryOf(operation: SessionOperation, code: RejectionCode): Recovery {
  const ofOperation: Readonly<Partial<Record<RejectionCode, Recovery>>> = recoveries[operation];
  return ofOperation[code] ?? "wait";
}
