import { computed, signal, type Signal } from "@preact/signals";
import { describe, expect, test } from "vitest";

import { fakeScheduler, settled, type FakeScheduler } from "../test/fakes";
import type { PendingWrite } from "./device-record";
import type { Answer, Question, RecordedReadingSession, WordQuestion } from "./ports";
import { createQuiz, submissionToRead, type Quiz } from "./quiz";
import type { HeldAnswer } from "./quiz-record";

const session = "00000000-0000-4000-8000-000000000001";
const fox: Question = { id: "fox", text: "Who ran?", options: ["a fox", "a crow", "a dog"], rightOption: 0, quote: "A fox ran.", page: 7 };
const crow: Question = { id: "crow", text: "Who sang?", options: ["a fox", "a crow", "a dog"], rightOption: 1, quote: "A crow sang." };

function read(data: Partial<RecordedReadingSession>): Answer<RecordedReadingSession> {
  return { kind: "confirmed", data: { state: "completed", ...data } };
}

const earned = { points: 8, parts: [{ key: "reading", points: 8 }] };
const awaited = read({ questionsAwaited: true, earned });
const asked = read({ questions: [fox, crow], questionsAwaited: false, earned });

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

test("SCREEN-058 the score grows after an answered question", async () => {
  const grown = { points: 9, parts: [...earned.parts, { key: "right_answers", points: 1 }] };
  const { quiz } = device(asked, read({ questions: [{ ...fox, chosenOption: 0 }, crow], earned: grown }));
  await settled();
  expect(quiz.score.value?.line).toEqual({ message: "scoreMany", values: { count: "8" } });

  await quiz.refresh();

  expect(quiz.score.value?.line.values).toEqual({ count: "9" });
});

test("SCREEN-059 a reading session without a score shows none", async () => {
  const { quiz } = device(read({ questions: [fox] }));
  await settled();

  expect(quiz.score.value).toBeNull();
});

test("SCREEN-031 a reading session is read once the core server has its hand-in", () => {
  const submitted = { kind: "submitted", id: session, bookId: "b", startedAt: "", stoppedAt: "", summary: "", left: false } as const;
  const summary: PendingWrite = { kind: "summary", readingSessionId: session, text: "x", writtenAt: "" };
  const answer: PendingWrite = { kind: "answer", readingSessionId: session, questionId: "fox", option: 0 };

  expect(submissionToRead(submitted, [summary])).toBeNull();
  expect(submissionToRead(submitted, [answer])).toBe(session);
});

const why: Question = { id: "why", text: "Why did it run?", options: ["to hide", "to play", "to eat"], rightOption: 0, quote: "It hid.", page: 8 };
const feel: Question = { id: "feel", text: "How did it feel?", options: ["glad", "sad", "cross"], rightOption: 0, quote: "It sang." };

describe("SCREEN-037 the questions of both kinds", () => {
  test("they are one list, the basic ones first, numbered through", async () => {
    const { quiz } = device(read({ questions: [fox, crow], inferentialQuestions: [why, feel] }));
    await settled();
    const shown: (readonly [string, string, string])[] = [];

    for (let question = quiz.question.value; question !== null; question = quiz.question.value) {
      shown.push([question.text, question.number, question.count]);
      quiz.choose(0);
      quiz.next();
    }

    expect(shown).toEqual([
      ["Who ran?", "1", "4"],
      ["Who sang?", "2", "4"],
      ["Why did it run?", "3", "4"],
      ["How did it feel?", "4", "4"],
    ]);
    expect(quiz.state.value).toBe("answered");
  });

  test("they stay open while an inferential question has no answer", async () => {
    const { quiz } = device(read({ questions: [{ ...fox, chosenOption: 0 }], inferentialQuestions: [why] }));
    await settled();

    expect(quiz.state.value).toBe("open");
  });

  test("SCREEN-057 only an inferential question has the hint, and a source line of its own", async () => {
    const { quiz } = device(read({ questions: [fox], inferentialQuestions: [why, feel] }));
    await settled();

    expect(quiz.question.value).toMatchObject({ hint: null, source: { message: "bookSaysPage" } });
    quiz.choose(0);
    quiz.next();

    expect(quiz.question.value).toMatchObject({
      hint: "inferentialHint",
      source: { message: "tellsYouPage", values: { page: "8" } },
    });
    quiz.choose(0);
    quiz.next();

    expect(quiz.question.value).toMatchObject({ hint: "inferentialHint", source: { message: "tellsYou" } });
  });
});

describe("SCREEN-073 SCREEN-095 a word question", () => {
  const asked: WordQuestion = {
    id: "beak",
    text: "What does “beak” mean?",
    options: ["a bill", "a tail", "a nest"],
    rightOption: 0,
    quote: "A crow held it in its beak.",
    page: 3,
    askedAgain: false,
    word: "beak",
    explanation: "The hard mouth of a bird.",
  };
  const general: WordQuestion = { ...asked, quote: "" };
  delete (general as { page?: number }).page;

  async function answered(question: WordQuestion): Promise<Quiz> {
    const { quiz } = device(read({ wordQuestions: [question] }));
    await settled();
    return quiz;
  }

  test("of a sentence shows it before and after the answer, and no general meaning", async () => {
    const quiz = await answered(asked);
    const source = { message: "bookSaysPage", values: { page: "3" } };
    expect(quiz.question.value).toMatchObject({ source, quote: asked.quote });

    quiz.choose(0);

    expect(quiz.question.value).toMatchObject({ source, quote: asked.quote, aboutWord: { meaning: { isGeneral: false } } });
  });

  test("without a quote has no source and no quote, and says after the answer that the meaning is general", async () => {
    const quiz = await answered(general);
    expect(quiz.question.value).toMatchObject({ source: null, quote: null, aboutWord: { meaning: null } });

    quiz.choose(0);

    expect(quiz.question.value).toMatchObject({
      source: null,
      quote: null,
      aboutWord: { meaning: { word: "beak", explanation: asked.explanation, isGeneral: true } },
    });
  });

  test("without a quote and without its word shows neither", async () => {
    const deleted = { ...general, askedAgain: true };
    delete (deleted as { word?: string }).word;
    delete (deleted as { explanation?: string }).explanation;
    const quiz = await answered(deleted);

    quiz.choose(0);

    expect(quiz.question.value).toMatchObject({ source: null, quote: null, aboutWord: { meaning: null } });
  });
});

describe("SCREEN-056 the findings about a summary", () => {
  const answered = { questions: [{ ...fox, chosenOption: 0 }] };

  test("each has the heading of its kind and the sentence of the book", async () => {
    const summaryFindings = [
      { kind: "misunderstanding", text: "The fox did not sing.", summaryQuote: "The fox sang.", quote: "A crow sang.", page: 9 },
      { kind: "missing", text: "The fox ran.", quote: "A fox ran." },
    ];
    const { quiz } = device(read({ ...answered, summaryFindings }));
    await settled();

    expect(quiz.findings.value).toEqual([
      {
        heading: "findingMisunderstanding",
        text: "The fox did not sing.",
        source: { message: "bookSaysPage", values: { page: "9" } },
        quote: "A crow sang.",
      },
      {
        heading: "findingMissing",
        text: "The fox ran.",
        source: { message: "bookSays", values: {} },
        quote: "A fox ran.",
      },
    ]);
  });

  test("a kind that the app does not know has no heading", async () => {
    const { quiz } = device(read({ ...answered, summaryFindings: [{ kind: "praise", text: "Well told.", quote: "A fox ran." }] }));
    await settled();

    expect(quiz.findings.value).toMatchObject([{ heading: null, text: "Well told.", quote: "A fox ran." }]);
  });

  test("an answer of the core server without them shows as before", async () => {
    const { quiz } = device(read(answered));
    await settled();

    expect(quiz.findings.value).toEqual([]);
    expect(quiz.state.value).toBe("answered");
  });
});
