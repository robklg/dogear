import { signal, type Signal } from "@preact/signals";
import { expect, test } from "vitest";

import { fakeScheduler, settled, type FakeScheduler } from "../test/fakes";
import { createAssessment, submissionToAssess, type Assessment } from "./assessment";
import type { DeviceReadingSession, PendingWrite } from "./device-record";
import type { Answer, RecordedReadingSession } from "./ports";

const first = "00000000-0000-4000-8000-000000000001";
const second = "00000000-0000-4000-8000-000000000002";

const unassessed: Answer<RecordedReadingSession> = { kind: "confirmed", data: { state: "completed" } };
const assessed: Answer<RecordedReadingSession> = {
  kind: "confirmed",
  data: { state: "completed", assessment: { score: 70 } },
};
const unreachable: Answer<RecordedReadingSession> = { kind: "unreachable" };

interface Device {
  readonly scheduler: FakeScheduler;
  readonly readingSessionId: Signal<string | null>;
  /** Whether the core server confirmed the sign-in of the account of the reading session. */
  readonly maySend: Signal<boolean>;
  readonly assessment: Assessment;
  /** The reading sessions that were asked for, in order. */
  readonly asked: readonly string[];
  readonly expired: () => number;
}

type Read = (readingSessionId: string) => Promise<Answer<RecordedReadingSession>>;

function deviceThatReads(read: Read, scoreFollows = true): Device {
  const scheduler = fakeScheduler();
  const readingSessionId = signal<string | null>(null);
  const maySend = signal(true);
  const asked: string[] = [];
  let expired = 0;
  const assessment = createAssessment({
    reads: {
      getReadingSession: async (id) => {
        asked.push(id);
        return read(id);
      },
    },
    scheduler,
    readingSessionId,
    scoreFollows: signal(scoreFollows),
    maySend,
    onNotSignedIn: () => {
      expired += 1;
    },
  });
  return { scheduler, readingSessionId, maySend, assessment, asked, expired: () => expired };
}

/** A device whose core server gives the answers in order, and then none. */
function device(...answers: Answer<RecordedReadingSession>[]): Device {
  return deviceThatReads(async () => Promise.resolve(answers.shift() ?? unreachable));
}

test("SCREEN-031 a reading session without a summary is asked for once, and waits for no score", async () => {
  const { scheduler, readingSessionId, assessment, asked } = deviceThatReads(
    async () => Promise.resolve(unassessed),
    false,
  );

  readingSessionId.value = first;
  await settled();

  expect(scheduler.delays()).toEqual([]);
  expect(asked).toEqual([first]);
  expect(assessment.notice.value).toBeNull();
  expect(assessment.recorded.value).toEqual({ state: "completed" });
});

test("a score that arrived stays while the reading session cannot be asked for again", async () => {
  const { readingSessionId, assessment } = device(assessed, unreachable);
  readingSessionId.value = first;
  await settled();

  await assessment.refresh();

  expect(assessment.state.value).toEqual({ kind: "arrived", score: 70 });
});

/** A device whose core server answers when the test says so, in the order of the requests. */
function slowDevice(): Device & { readonly answer: (answer: Answer<RecordedReadingSession>) => Promise<void> } {
  const waiting: ((answer: Answer<RecordedReadingSession>) => void)[] = [];
  const made = deviceThatReads(
    async () =>
      new Promise((resolve) => {
        waiting.push(resolve);
      }),
  );
  return {
    ...made,
    answer: async (answer) => {
      waiting.shift()?.(answer);
      return settled();
    },
  };
}

test("without a submitted reading session there is nothing to say and nothing is asked", async () => {
  const { assessment, asked } = device(assessed);
  await settled();

  expect(assessment.state.value).toEqual({ kind: "none" });
  expect(assessment.notice.value).toBeNull();
  expect(asked).toEqual([]);
});

test("the assessment of a submitted reading session is asked for and shown as a score", async () => {
  const { readingSessionId, assessment, asked } = device(assessed);

  readingSessionId.value = first;
  expect(assessment.state.value).toEqual({ kind: "awaited" });
  expect(assessment.notice.value).toBe("assessmentAwaited");
  await settled();

  expect(asked).toEqual([first]);
  expect(assessment.state.value).toEqual({ kind: "arrived", score: 70 });
  expect(assessment.notice.value).toBe("assessmentScore");
  expect(assessment.score.value).toBe("70");
});

test("an assessment that is not there yet is asked for again, further apart each time", async () => {
  const { scheduler, readingSessionId, assessment, asked } = device(unassessed, unassessed, assessed);

  readingSessionId.value = first;
  await settled();
  expect(assessment.state.value).toEqual({ kind: "awaited" });
  expect(scheduler.delays()).toEqual([1_000]);

  scheduler.runNext();
  await settled();
  expect(scheduler.delays()).toEqual([2_000]);

  scheduler.runNext();
  await settled();
  expect(asked).toEqual([first, first, first]);
  expect(assessment.state.value).toEqual({ kind: "arrived", score: 70 });
  expect(scheduler.delays()).toEqual([]);
});

test("a core server that does not answer is asked again", async () => {
  const { scheduler, readingSessionId, assessment } = device(unreachable, assessed);

  readingSessionId.value = first;
  await settled();
  expect(assessment.state.value).toEqual({ kind: "awaited" });

  scheduler.runNext();
  await settled();
  expect(assessment.state.value).toEqual({ kind: "arrived", score: 70 });
});

test("an assessment that waits for a retry is asked for at once when the app wakes", async () => {
  const { scheduler, readingSessionId, assessment } = device(unreachable, assessed);
  readingSessionId.value = first;
  await settled();

  await assessment.wake();

  expect(assessment.state.value).toEqual({ kind: "arrived", score: 70 });
  expect(scheduler.delays()).toEqual([]);
});

test("an assessment that arrived is not asked for again when the app wakes", async () => {
  const { readingSessionId, assessment, asked } = device(assessed);
  readingSessionId.value = first;
  await settled();

  await assessment.wake();

  expect(asked).toEqual([first]);
});

test.each<[string, Answer<RecordedReadingSession>]>([
  ["the core server does not know", { kind: "rejected", code: "reading_session_unknown" }],
  ["has no summary on the core server", { kind: "confirmed", data: { state: "awaiting_summary" } }],
])("a reading session that %s gets no assessment and is not asked for again", async (_name, answer) => {
  const { scheduler, readingSessionId, assessment } = device(answer);

  readingSessionId.value = first;
  await settled();

  expect(assessment.state.value).toEqual({ kind: "absent" });
  expect(assessment.notice.value).toBeNull();
  expect(scheduler.delays()).toEqual([]);
});

test("a request that is answered 'not signed in' ends the sign-in", async () => {
  const { scheduler, readingSessionId, expired } = device({ kind: "notSignedIn" });

  readingSessionId.value = first;
  await settled();

  expect(expired()).toBe(1);
  expect(scheduler.delays()).toEqual([]);
});

test("the answer about an earlier reading session does not count for the next one", async () => {
  const { scheduler, readingSessionId, assessment, asked } = device(assessed, unassessed);

  readingSessionId.value = first;
  readingSessionId.value = second;
  await settled();

  expect(asked).toEqual([first, second]);
  expect(assessment.state.value).toEqual({ kind: "awaited" });
  expect(scheduler.delays()).toEqual([1_000]);
});

test("a retry does not outlive its reading session", async () => {
  const { scheduler, readingSessionId, assessment } = device(unassessed);
  readingSessionId.value = first;
  await settled();

  readingSessionId.value = null;

  expect(assessment.state.value).toEqual({ kind: "none" });
  expect(scheduler.delays()).toEqual([]);
});

test("nothing is asked before the core server has confirmed the sign-in", async () => {
  const { readingSessionId, maySend, assessment, asked } = device(assessed);
  maySend.value = false;

  readingSessionId.value = first;
  await settled();
  expect(asked).toEqual([]);
  expect(assessment.state.value).toEqual({ kind: "none" });

  maySend.value = true;
  await settled();
  expect(assessment.state.value).toEqual({ kind: "arrived", score: 70 });
});

test("an assessment that arrived stays, and is not asked for again, when the sign-in is confirmed once more", async () => {
  const { readingSessionId, maySend, assessment, asked } = device(assessed);
  readingSessionId.value = first;
  await settled();

  maySend.value = false;
  expect(assessment.state.value).toEqual({ kind: "arrived", score: 70 });
  maySend.value = true;
  await settled();

  expect(assessment.state.value).toEqual({ kind: "arrived", score: 70 });
  expect(asked).toEqual([first]);
});

test("an assessment that is awaited is asked for again when the sign-in is confirmed once more", async () => {
  const { scheduler, readingSessionId, maySend, assessment, asked } = device(unassessed, assessed);
  readingSessionId.value = first;
  await settled();

  maySend.value = false;
  expect(scheduler.delays()).toEqual([]);
  maySend.value = true;
  await settled();

  expect(asked).toEqual([first, first]);
  expect(assessment.state.value).toEqual({ kind: "arrived", score: 70 });
});

test("a late answer 'not signed in' does not end a new sign-in of the same account", async () => {
  const { readingSessionId, maySend, assessment, asked, expired, answer } = slowDevice();
  readingSessionId.value = first;

  // The account signs out and in again while the request is under way.
  maySend.value = false;
  maySend.value = true;
  await answer({ kind: "notSignedIn" });

  expect(expired()).toBe(0);
  expect(asked).toEqual([first, first]);
  await answer(assessed);
  expect(assessment.state.value).toEqual({ kind: "arrived", score: 70 });
});

test("a late answer does not count once a later request has been sent", async () => {
  const { readingSessionId, maySend, assessment, answer } = slowDevice();
  readingSessionId.value = first;
  maySend.value = false;
  maySend.value = true;

  await answer({ kind: "rejected", code: "reading_session_unknown" });

  expect(assessment.state.value).toEqual({ kind: "awaited" });
});

const stopped = {
  id: first,
  bookId: "00000000-0000-4000-8000-00000000000b",
  startedAt: "2026-03-14T16:00:00.000Z",
  stoppedAt: "2026-03-14T16:20:00.000Z",
};
const submitted: DeviceReadingSession = { kind: "submitted", ...stopped, summary: "A fox outwits a crow.", left: false };
const summaryOf = (readingSessionId: string): PendingWrite => ({
  kind: "summary",
  readingSessionId,
  text: "A fox outwits a crow.",
  writtenAt: "2026-03-14T16:25:00.000Z",
});

test("a submitted reading session is assessed once the core server has answered its writes", () => {
  expect(submissionToAssess(submitted, [])).toBe(first);
  expect(submissionToAssess(submitted, [summaryOf(second)])).toBe(first);
});

test("a submitted reading session with a pending write is not asked for yet", () => {
  expect(submissionToAssess(submitted, [summaryOf(first)])).toBeNull();
});

test("a reading session without a submitted summary has no assessment to ask for", () => {
  expect(submissionToAssess({ kind: "awaitingSummary", ...stopped, draft: "", scanned: true }, [])).toBeNull();
  expect(submissionToAssess({ kind: "none" }, [])).toBeNull();
});
