import { signal } from "@preact/signals";
import { expect, test } from "vitest";

import {
  CLOCK_START,
  fakeClock,
  fakeScheduler,
  fakeStorage,
  fakeUuidSource,
  fakeUuid,
  settled,
} from "../test/fakes";
import type { Answer } from "./ports";
import type { Skill } from "./skills";
import { createReading, type Owner, type Reading } from "./reading";

/** An answer that every write can get. */
type AnyAnswer = Answer<unknown, "request_malformed">;

const bookworm ="00000000-0000-4000-8000-00000000000a";
const storyteller = "00000000-0000-4000-8000-00000000000c";
const bookId = "00000000-0000-4000-8000-00000000000b";
const first = fakeUuid(1);
const second = fakeUuid(2);

test("DEVICE-004 an answer that arrives after another account took over leaves its record alone", async () => {
  const owner = signal<Owner | null>({ accountId: bookworm, maySend: true });
  const sent: string[] = [];
  const answers: ((answer: AnyAnswer) => void)[] = [];
  const send = async (readingSessionId: string): Promise<AnyAnswer> =>
    new Promise((resolve) => {
      sent.push(readingSessionId);
      answers.push(resolve);
    });
  const reading = createReading({
    writes: { startReadingSession: send, stopReading: send, recordTimer: send, submitSummary: send, completeWithoutSummary: send, finishBook: send, discardReadingSession: send, requestAssessment: send, answerQuestion: send, stateReadingTime: send },
    storage: fakeStorage(),
    clock: fakeClock(),
    scheduler: fakeScheduler(),
    newId: fakeUuidSource(),
    owner,
    onNotSignedIn: () => undefined,
    onDiscarded: () => undefined,
    summaryAsked: signal(true),
    goals: signal([]),
  });

  reading.start(bookId);
  owner.value = { accountId: storyteller, maySend: true };
  reading.start(bookId);
  answers[0]?.({ kind: "rejected", code: "request_malformed" });
  await settled();

  expect(reading.rejections.value).toEqual([]);
  expect(reading.pendingWrites.value).toHaveLength(1);
  expect(sent).toEqual([first, second]);

  owner.value = { accountId: bookworm, maySend: false };
  expect(reading.rejections.value).toEqual([]);
  expect(reading.pendingWrites.value).toEqual([
    { kind: "start", readingSessionId: first, bookId, startedAt: CLOCK_START },
  ]);
});

test("DEVICE-016 each start takes the goals that the device holds then", () => {
  const goals = signal<readonly Skill[]>(["vocabulary"]);
  const send = async (): Promise<AnyAnswer> => new Promise(() => undefined);
  const reading = createReading({
    writes: { startReadingSession: send, stopReading: send, recordTimer: send, submitSummary: send, completeWithoutSummary: send, finishBook: send, discardReadingSession: send, requestAssessment: send, answerQuestion: send, stateReadingTime: send },
    storage: fakeStorage(),
    clock: fakeClock(),
    scheduler: fakeScheduler(),
    newId: fakeUuidSource(),
    owner: signal<Owner | null>({ accountId: bookworm, maySend: false }),
    onNotSignedIn: () => undefined,
    onDiscarded: () => undefined,
    summaryAsked: signal(true),
    goals,
  });
  reading.start(bookId);

  goals.value = ["reading_speed"];
  expect(reading.sessions.value.map((held) => held.goals)).toEqual([["vocabulary"]]);
  reading.stop();
  reading.setAside();
  reading.startInstead([first], bookId);

  expect(reading.pendingWrites.value.at(-1)).toEqual({
    kind: "start",
    readingSessionId: second,
    bookId,
    startedAt: CLOCK_START,
    goals: ["reading_speed"],
  });
});

test("the answer to a write that another tab has settled is ignored", async () => {
  const storage = fakeStorage();
  const newId = fakeUuidSource();
  const owner = signal<Owner | null>({ accountId: bookworm, maySend: true });
  function tab(): { readonly reading: Reading; readonly answers: ((answer: AnyAnswer) => void)[] } {
    const answers: ((answer: AnyAnswer) => void)[] = [];
    const send = async (): Promise<AnyAnswer> =>
      new Promise((resolve) => {
        answers.push(resolve);
      });
    const reading = createReading({
      writes: { startReadingSession: send, stopReading: send, recordTimer: send, submitSummary: send, completeWithoutSummary: send, finishBook: send, discardReadingSession: send, requestAssessment: send, answerQuestion: send, stateReadingTime: send },
      storage,
      clock: fakeClock(),
      scheduler: fakeScheduler(),
      newId,
      owner,
      onNotSignedIn: () => undefined,
      onDiscarded: () => undefined,
    summaryAsked: signal(true),
    goals: signal([]),
    });
    return { reading, answers };
  }
  const one = tab();
  const other = tab();

  one.reading.start(bookId);
  other.reading.reload();
  void other.reading.flush();
  one.answers[0]?.({ kind: "confirmed", data: null });
  await settled();
  other.answers[0]?.({ kind: "rejected", code: "request_malformed" });
  await settled();

  expect(other.reading.rejections.value).toEqual([]);
  expect(other.reading.pendingWrites.value).toEqual([]);
  one.reading.reload();
  expect(one.reading.rejections.value).toEqual([]);
});

test("a write of one account that is answered 'not signed in' does not end the sign-in of another", async () => {
  const owner = signal<Owner | null>({ accountId: bookworm, maySend: true });
  const answers: ((answer: AnyAnswer) => void)[] = [];
  const send = async (): Promise<AnyAnswer> =>
    new Promise((resolve) => {
      answers.push(resolve);
    });
  let ended = 0;
  const reading = createReading({
    writes: { startReadingSession: send, stopReading: send, recordTimer: send, submitSummary: send, completeWithoutSummary: send, finishBook: send, discardReadingSession: send, requestAssessment: send, answerQuestion: send, stateReadingTime: send },
    storage: fakeStorage(),
    clock: fakeClock(),
    scheduler: fakeScheduler(),
    newId: fakeUuidSource(),
    owner,
    onNotSignedIn: () => {
      ended += 1;
    },
    onDiscarded: () => undefined,
    summaryAsked: signal(true),
    goals: signal([]),
  });

  reading.start(bookId);
  owner.value = { accountId: storyteller, maySend: true };
  answers[0]?.({ kind: "notSignedIn" });
  await settled();
  expect(ended).toBe(0);

  reading.start(bookId);
  answers[1]?.({ kind: "notSignedIn" });
  await settled();
  expect(ended).toBe(1);
});

test("a late answer 'not signed in' does not end a new sign-in of the same account, and the write is sent again", async () => {
  const owner = signal<Owner | null>({ accountId: bookworm, maySend: true });
  const answers: ((answer: AnyAnswer) => void)[] = [];
  const send = async (): Promise<AnyAnswer> =>
    new Promise((resolve) => {
      answers.push(resolve);
    });
  let ended = 0;
  const reading = createReading({
    writes: { startReadingSession: send, stopReading: send, recordTimer: send, submitSummary: send, completeWithoutSummary: send, finishBook: send, discardReadingSession: send, requestAssessment: send, answerQuestion: send, stateReadingTime: send },
    storage: fakeStorage(),
    clock: fakeClock(),
    scheduler: fakeScheduler(),
    newId: fakeUuidSource(),
    owner,
    onNotSignedIn: () => {
      ended += 1;
    },
    onDiscarded: () => undefined,
    summaryAsked: signal(true),
    goals: signal([]),
  });
  reading.start(bookId);

  // The account signs out and in again while the write is under way.
  owner.value = null;
  owner.value = { accountId: bookworm, maySend: true };
  answers[0]?.({ kind: "notSignedIn" });
  await settled();

  expect(ended).toBe(0);
  expect(answers).toHaveLength(2);
  answers[1]?.({ kind: "confirmed", data: null });
  await settled();
  expect(reading.pendingWrites.value).toEqual([]);
});

test("a check that confirms the same sign-in again leaves a write under way as it is", async () => {
  const owner = signal<Owner | null>({ accountId: bookworm, maySend: true });
  const answers: ((answer: AnyAnswer) => void)[] = [];
  const send = async (): Promise<AnyAnswer> =>
    new Promise((resolve) => {
      answers.push(resolve);
    });
  let ended = 0;
  const reading = createReading({
    writes: { startReadingSession: send, stopReading: send, recordTimer: send, submitSummary: send, completeWithoutSummary: send, finishBook: send, discardReadingSession: send, requestAssessment: send, answerQuestion: send, stateReadingTime: send },
    storage: fakeStorage(),
    clock: fakeClock(),
    scheduler: fakeScheduler(),
    newId: fakeUuidSource(),
    owner,
    onNotSignedIn: () => {
      ended += 1;
    },
    onDiscarded: () => undefined,
    summaryAsked: signal(true),
    goals: signal([]),
  });
  reading.start(bookId);

  owner.value = { accountId: bookworm, maySend: true };
  answers[0]?.({ kind: "notSignedIn" });
  await settled();

  expect(ended).toBe(1);
});
