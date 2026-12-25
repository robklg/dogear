import { computed, signal, type Signal } from "@preact/signals";
import { describe, expect, test } from "vitest";

import { fakeScheduler, settled, type FakeScheduler } from "../test/fakes";
import type { PendingWrite } from "./device-record";
import type { Answer, Question, RecordedReadingSession } from "./ports";
import { createQuiz, submissionToRead, type Quiz } from "./quiz";
import type { HeldAnswer } from "./quiz-record";

const session = "00000000-0000-4000-8000-000000000001";
const fox: Question = { id: "fox", text: "Who ran?", options: ["a fox", "a crow", "a dog"], rightOption: 0, quote: "A fox ran.", page: 7 };
const crow: Question = { id: "crow", text: "Who sang?", options: ["a fox", "a crow", "a dog"], rightOption: 1, quote: "A crow sang." };

function read(data: Partial<RecordedReadingSession>): Answer<RecordedReadingSession> {
  return { kind: "confirmed", data: { state: "completed", ...data } };
}

const awaited = read({ questionsAwaited: true, score: { unit: "stars", amount: 4 } });
const asked = read({ questions: [fox, crow], questionsAwaited: false, score: { unit: "stars", amount: 4 } });

interface Device {
  readonly scheduler: FakeScheduler;
  readonly quiz: Quiz;
  readonly answered: Signal<readonly HeldAnswer[]>;
}

function device(...answers: Answer<RecordedReadingSession>[]): Device {
  const scheduler = fakeScheduler();
  const answered = signal<readonly HeldAnswer[]>([]);
  const quiz = createQuiz({
    reads: { getReadingSession: async () => Promise.resolve(answers.shift() ?? { kind: "unreachable" }) },
    scheduler,
    readingSessionId: signal(session),
    answered,
    unsent: computed(() => answered.value.length),
    takenTime: signal(null),
    answer: (readingSessionId, questionId, option) => {
      answered.value = [...answered.value, { readingSessionId, questionId, option }];
    },
    maySend: signal(true),
    isTelling: signal(false),
    onNotSignedIn: () => expect.fail("signed out"),
  });
  return { scheduler, quiz, answered };
}

describe("SCREEN-037 the questions of a reading session", () => {
  test("they are asked one at a time, and an answer shows the right one with its page and quote", async () => {
    const { quiz } = device(asked);
    await settled();

    expect(quiz.question.value).toMatchObject({ text: "Who ran?", number: "1", count: "2", result: null });
    quiz.choose(1);

    expect(quiz.question.value).toMatchObject({
      text: "Who ran?",
      options: [
        { text: "a fox", mark: "right" },
        { text: "a crow", mark: "chosen" },
        { text: "a dog", mark: "none" },
      ],
      result: { message: "answerWrong", values: { answer: "a fox" } },
      source: { message: "bookSaysPage", values: { page: "7" } },
      quote: "A fox ran.",
    });
    quiz.next();
    quiz.choose(1);

    expect(quiz.question.value).toMatchObject({
      text: "Who sang?",
      result: { message: "answerRight" },
      source: { message: "bookSays" },
    });
    quiz.next();
    expect(quiz.question.value).toBeNull();
    expect(quiz.state.value).toBe("answered");
  });

  test("a question takes one answer", async () => {
    const { quiz, answered } = device(asked);
    await settled();

    quiz.choose(1);
    quiz.choose(0);

    expect(answered.value).toEqual([{ readingSessionId: session, questionId: "fox", option: 1 }]);
  });

  test("an answer stays once the core server has it and the device no longer holds it", async () => {
    const { quiz, answered } = device(asked);
    await settled();
    quiz.choose(0);
    quiz.next();

    answered.value = [];

    expect(quiz.question.value).toMatchObject({ text: "Who sang?" });
  });

  test("a question that the core server holds as answered is not asked", async () => {
    const { quiz } = device(read({ questions: [{ ...fox, chosenOption: 2 }, crow] }));
    await settled();

    expect(quiz.question.value).toMatchObject({ text: "Who sang?", number: "2" });
  });
});

describe("SCREEN-038 questions that are not there yet hold up nobody", () => {
  test("they are asked for until they arrive", async () => {
    const { quiz, scheduler } = device(awaited, asked);
    await settled();

    expect(quiz.state.value).toBe("awaited");
    expect(scheduler.delays()).toContain(1_000);
    await quiz.wake();

    expect(quiz.state.value).toBe("open");
  });

  test("after 30 seconds the app says that it takes longer, and can look again", async () => {
    const { quiz, scheduler } = device(awaited, asked);
    await settled();
    expect(quiz.notice.value).toBe("questionsAwaited");

    // The wait of 30 seconds was scheduled first.
    expect(scheduler.delays()[0]).toBe(30_000);
    scheduler.runNext();
    expect(quiz.notice.value).toBe("questionsSlow");

    quiz.lookAgain();
    await settled();
    expect(quiz.state.value).toBe("open");
    expect(quiz.notice.value).toBe("questionsReady");
  });

  test.each([
    ["no question can come", read({ questionsAwaited: false })],
    ["it is not completed", read({ state: "awaiting_summary" })],
    ["the core server does not know it", { kind: "rejected", code: "reading_session_unknown" } as const],
  ])("there are none when %s", async (_, answer) => {
    const { quiz, scheduler } = device(answer);
    await settled();

    expect(quiz.state.value).toBe("none");
    expect(quiz.notice.value).toBeNull();
    expect(scheduler.delays()).toEqual([]);
  });
});

test.each([
  [{ unit: "stars", amount: 1 }, "scoreOneStar"],
  [{ unit: "stars", amount: 6 }, "scoreStars"],
  [{ unit: "points", amount: 40 }, "scorePoints"],
] as const)("SCREEN-031 the score %o is told as %s", async (score, message) => {
  const { quiz } = device(read({ score }));
  await settled();

  expect(quiz.score.value).toEqual({ message, values: { count: String(score.amount) } });
});

test("SCREEN-031 a reading session is read once the core server has its hand-in", () => {
  const submitted = { kind: "submitted", id: session, bookId: "b", startedAt: "", stoppedAt: "", summary: "", left: false } as const;
  const summary: PendingWrite = { kind: "summary", readingSessionId: session, text: "x", writtenAt: "" };
  const answer: PendingWrite = { kind: "answer", readingSessionId: session, questionId: "fox", option: 0 };

  expect(submissionToRead(submitted, [summary])).toBeNull();
  expect(submissionToRead(submitted, [answer])).toBe(session);
});
