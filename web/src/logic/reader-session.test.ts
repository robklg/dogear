import { signal } from "@preact/signals";
import { expect, test } from "vitest";

import { knownLanguage } from "../mock/language";
import { fakeClock, fakeScheduler, fakeStorage, settled } from "../test/fakes";
import { createChosenReaderSession } from "./chosen-reader-session";
import type { Answer, Question, ReadingSessionInFull, WordQuestion } from "./ports";
import { createReaderSession, shownReaderSession } from "./reader-session";
import type { UnknownSession } from "./view";

const reader = "00000000-0000-4000-8000-00000000000a";
const parent = "00000000-0000-4000-8000-00000000000c";
const bookId = "00000000-0000-4000-8000-000000000001";
const otherBook = "00000000-0000-4000-8000-000000000002";
const one = "00000000-0000-4000-8000-000000000011";
const two = "00000000-0000-4000-8000-000000000012";

const book = { id: bookId, title: "The Fox and the Crow", author: "Aesop", language: knownLanguage("en"), hasCover: true };

function read(over: Partial<ReadingSessionInFull> = {}): ReadingSessionInFull {
  return {
    id: one,
    state: "completed",
    startedAt: "2026-03-13T10:05:00",
    stoppedAt: "2026-03-13T10:25:00",
    book,
    day: "2026-03-13",
    ...over,
  };
}

const LOOKING = { today: "2026-03-14", locale: "en", coverOf: (id: string) => `/covers/${id}` };

const fox: Question = { id: "fox", text: "Who ran?", options: ["A fox", "A crow", "A hare"], rightOption: 0, quote: "The fox ran.", page: 3 };
const why: Question = { id: "why", text: "Why?", options: ["to hide", "to play", "to eat"], rightOption: 1, quote: "It hid." };

function word(id: string, askedAgain: boolean, of: string): WordQuestion {
  return { ...fox, id, askedAgain, word: "beak", explanation: "The mouth of a bird.", bookId: of };
}

test("SCREEN-105 the book, the day, the start and the reading time, else the time of the timer without pauses", () => {
  const shown = shownReaderSession(read({ readingTime: { minutes: 12, asked: false } }), LOOKING);
  expect(shown.book).toEqual({ title: book.title, author: "Aesop", cover: `/covers/${bookId}` });
  expect(shown.day).toBe("Friday, March 13");
  expect(shown.start).toBe("10:05 AM");
  expect(shown.time).toEqual([{ key: "reading_minutes", value: "12 min", name: "statisticReadingTime" }]);

  const paused = shownReaderSession(
    read({
      day: "2025-03-13",
      book: { ...book, author: undefined as never, hasCover: false },
      intervals: [
        { startedAt: "2026-03-13T10:00:00Z", stoppedAt: "2026-03-13T10:05:00Z" },
        { startedAt: "2026-03-13T11:00:00Z", stoppedAt: "2026-03-13T11:03:30Z" },
      ],
    }),
    LOOKING,
  );
  expect(paused.day).toBe("Thursday, March 13, 2025");
  expect(paused.book.cover).toBeNull();
  expect(paused.time[0]?.value).toBe("8 min");
  expect(shownReaderSession(read(), LOOKING).time[0]?.value).toBe("20 min");
});

test("SCREEN-105 the score speaks about the reader, with the note of the limit, and none where none is told", () => {
  const earned = { points: 3, parts: [{ key: "reading", points: 3, limited: true }] };

  const { score } = shownReaderSession(read({ earned }), LOOKING);

  expect(score?.line).toMatchObject({ message: "readerScoreMany", values: { count: "3" } });
  expect(score?.note).toBe("readerScoreLimited");
  expect(shownReaderSession(read({ earned: { points: 1, parts: [{ key: "reading", points: 1 }] } }), LOOKING).score)
    .toMatchObject({ line: { message: "readerScoreOne" }, note: null });
  expect(shownReaderSession(read({ earned: { points: 0, parts: [{ key: "reading", points: 0 }] } }), LOOKING).score)
    .toMatchObject({ line: { message: "scoreNone" } });
  expect(shownReaderSession(read(), LOOKING).score).toBeNull();
});

test("SCREEN-105 the summary and the findings, of a kind that the app does not know without a heading", () => {
  const finding = { text: "Not so.", quote: "It hid.", page: 2 };
  const shown = shownReaderSession(
    read({
      summary: { text: "A crow." },
      questions: [{ ...fox, chosenOption: 0 }],
      summaryFindings: [
        { ...finding, kind: "misunderstanding" },
        { ...finding, kind: "missing" },
        { ...finding, kind: "other" },
      ],
    }),
    LOOKING,
  );

  expect(shown.summary).toBe("A crow.");
  expect(shown.findings.map(({ heading }) => heading)).toEqual(["findingMisunderstanding", "readerFindingMissing", null]);
  expect(shown.findingsAwaited).toBe(false);
});

test("SCREEN-105 the line about the findings shows only where a summary and an open question are there", () => {
  const awaited = (over: Partial<ReadingSessionInFull>): boolean => shownReaderSession(read(over), LOOKING).findingsAwaited;
  const summary = { text: "A crow." };

  expect(awaited({ summary, questions: [fox] })).toBe(true);
  expect(awaited({ questions: [fox] })).toBe(false);
  expect(awaited({ summary })).toBe(false);
  expect(awaited({ summary, questions: [{ ...fox, chosenOption: 1 }] })).toBe(false);
});

test("SCREEN-105 the questions in the order of the reader, with the right and the chosen option", () => {
  const shown = shownReaderSession(
    read({
      questions: [{ ...fox, chosenOption: 0 }],
      inferentialQuestions: [{ ...why, chosenOption: 0 }],
      wordQuestions: [word("own", false, bookId), { ...word("again", true, bookId), chosenOption: 0 }],
    }),
    LOOKING,
  );

  expect(shown.questions.map(({ number, count }) => [number, count])).toEqual([
    ["1", "4"],
    ["2", "4"],
    ["3", "4"],
    ["4", "4"],
  ]);
  const [right, wrong, own, again] = shown.questions;
  expect(right?.options[0]).toEqual({ text: "A fox", right: true, chosen: true });
  expect(right?.result.message).toBe("readerAnswerRight");
  expect(right?.hint).toBeNull();
  expect(right?.source).toMatchObject({ message: "bookSaysPage" });
  expect(wrong?.options.map(({ right: isRight, chosen }) => [isRight, chosen])).toEqual([
    [false, true],
    [true, false],
    [false, false],
  ]);
  expect(wrong?.result.message).toBe("readerAnswerWrong");
  expect(wrong?.hint?.message).toBe("readerInferentialHint");
  expect(wrong?.source?.message).toBe("readerTellsYou");
  expect(own?.options[0]).toEqual({ text: "A fox", right: true, chosen: false });
  expect(own?.result.message).toBe("readerAnswerNone");
  // The explanation of a word of this reading session stands with the unknown words.
  expect(own?.aboutWord).toEqual({ language: "en", meaning: null });
  expect(again?.hint).toMatchObject({ message: "readerWordAgain", values: { title: book.title } });
  expect(again?.aboutWord?.meaning).toEqual({ word: "beak", explanation: "The mouth of a bird.", isGeneral: false });
});

test("SCREEN-105 a question about a word that the app found on no page shows no sentence", () => {
  const shown = shownReaderSession(read({ wordQuestions: [{ ...word("own", false, bookId), quote: "" }] }), LOOKING);

  expect(shown.questions[0]).toMatchObject({ source: null, quote: null });
});

test("SCREEN-105 a word of an earlier reading session in another book is told without a title", () => {
  const shown = shownReaderSession(read({ wordQuestions: [word("again", true, otherBook)] }), LOOKING);

  expect(shown.questions[0]?.hint?.message).toBe("readerWordAgainOther");
  expect(shown.questions[0]?.aboutWord?.language).toBeNull();
});

test("SCREEN-105 without a question one line says that they are awaited, or that none was asked", () => {
  expect(shownReaderSession(read({ questionsAwaited: true }), LOOKING).noQuestions).toBe("readerQuestionsAwaited");
  expect(shownReaderSession(read({ questionsAwaited: false }), LOOKING).noQuestions).toBe("readerQuestionsNone");
  expect(shownReaderSession(read({ questions: [fox] }), LOOKING).noQuestions).toBeNull();
});

test("SCREEN-105 the words with their explanations, and no line about a missing one while the questions are awaited", () => {
  const named = { language: "en", bookId, learned: true };
  const unknownWords = [
    { ...named, id: "a", text: "beak", explanation: "The mouth of a bird.", quote: "Its beak." },
    { ...named, id: "b", text: "lantern", explanation: "A lamp." },
    { ...named, id: "c", text: "perched" },
  ];

  const shown = shownReaderSession(read({ unknownWords }), LOOKING);
  const awaited = shownReaderSession(read({ unknownWords, questionsAwaited: true }), LOOKING);

  expect(shown.words).toEqual([
    { id: "a", text: "beak", language: "en", explanation: "The mouth of a bird.", isGeneral: false, unexplained: null },
    { id: "b", text: "lantern", language: "en", explanation: "A lamp.", isGeneral: true, unexplained: null },
    { id: "c", text: "perched", language: "en", explanation: null, isGeneral: false, unexplained: "readerWordUnexplained" },
  ]);
  expect(awaited.words?.map(({ explanation, unexplained }) => [explanation, unexplained])).toEqual([
    ["The mouth of a bird.", null],
    ["A lamp.", null],
    [null, null],
  ]);
  expect(shownReaderSession(read({ unknownWords: [] }), LOOKING).words).toEqual([]);
  expect(shownReaderSession(read(), LOOKING).words).toBeNull();
});

/** The read of a parent, on a core server that answers what `answer` gives. */
function device(answer: (id: string) => Answer<ReadingSessionInFull> | Promise<Answer<ReadingSessionInFull>>) {
  const asked: string[] = [];
  const scheduler = fakeScheduler();
  const maySend = signal(true);
  let signedOut = 0;
  const accountId = signal<string | null>(parent);
  const chosen = createChosenReaderSession({ storage: fakeStorage(), accountId });
  const unknownSession = signal<UnknownSession | null>(null);
  const shown = signal(false);
  const opened: string[] = [];
  const session = createReaderSession({
    api: {
      getReadingSessionOfReader: async (_, id) => {
        asked.push(id);
        return answer(id);
      },
    },
    covers: { ofBook: (id) => id },
    chosen,
    unknownSession,
    open: (route) => {
      opened.push(route);
      shown.value = true;
    },
    scheduler,
    accountId,
    readerId: signal<string | null>(reader),
    shown,
    maySend,
    unanswered: signal(false),
    clock: fakeClock(),
    onNotSignedIn: () => {
      signedOut += 1;
    },
  });
  return { session, asked, opened, shown, unknownSession, scheduler, maySend, signedOut: () => signedOut };
}

test("SCREEN-105 out of reach is told, asked again with backoff and on wake, and what shows stays", async () => {
  let reachable = false;
  const { session, asked, scheduler } = device(() =>
    reachable ? { kind: "confirmed", data: read() } : { kind: "unreachable" },
  );

  session.choose(one, "readerSession");
  await settled();
  expect(session.notice.value).toBe("readerReadingOffline");
  expect(scheduler.delays()).toHaveLength(1);

  reachable = true;
  scheduler.runNext();
  await settled();
  expect(session.shown.value).not.toBeNull();
  expect(session.notice.value).toBeNull();

  reachable = false;
  await session.wake();
  expect(session.shown.value).not.toBeNull();
  expect(session.notice.value).toBeNull();
  expect(asked).toHaveLength(3);
});

test("SCREEN-105 an earlier answer that comes late does not show under another choice", async () => {
  let arrive: ((answer: Answer<ReadingSessionInFull>) => void) | undefined;
  const first = new Promise<Answer<ReadingSessionInFull>>((resolve) => {
    arrive = resolve;
  });
  const { session } = device(async (id) =>
    id === one ? first : { kind: "confirmed", data: read({ id, day: "2026-03-12" }) },
  );

  session.choose(one, "readerSession");
  session.choose(two, "readerSession");
  await settled();
  arrive?.({ kind: "confirmed", data: read() });
  await settled();

  expect(session.shown.value?.day).toBe("Thursday, March 12");
});

test("SCREEN-105 nothing is asked while another screen shows or before the sign-in is confirmed", async () => {
  const { session, asked, shown, maySend } = device(() => ({ kind: "confirmed", data: read() }));
  maySend.value = false;

  session.choose(one, "readerSession");
  await settled();
  await session.wake();
  expect(asked).toEqual([]);

  shown.value = false;
  maySend.value = true;
  await settled();
  await session.wake();
  expect(asked).toEqual([]);

  shown.value = true;
  await settled();
  expect(asked).toEqual([one]);
});

test("SCREEN-105 an answer that nobody is signed in is passed on", async () => {
  const { session, signedOut } = device(() => ({ kind: "notSignedIn" }));

  session.choose(one, "readerSession");
  await settled();

  expect(signedOut()).toBe(1);
});

test("SCREEN-105 a choice opens its route and shows that reading session, and nothing of the one before", async () => {
  const { session, asked, opened, shown } = device((id) => ({ kind: "confirmed", data: read({ id, day: id === one ? "2026-03-13" : "2026-03-12" }) }));
  expect(asked).toEqual([]);

  session.choose(one, "readerSession");
  await settled();
  expect(session.shown.value?.day).toBe("Friday, March 13");
  expect(session.notice.value).toBeNull();

  shown.value = false;
  session.choose(two, "readerBookSession");
  expect(session.shown.value).toBeNull();
  await settled();

  expect(session.shown.value?.day).toBe("Thursday, March 12");
  expect(opened).toEqual(["readerSession", "readerBookSession"]);
  expect(asked).toEqual([one, two]);
});

test("SCREEN-105 an unknown reading session is told to the view, and asked for again when it is chosen again", async () => {
  let known = false;
  const { session, asked, shown, unknownSession } = device(() =>
    known ? { kind: "confirmed", data: read() } : { kind: "rejected", code: "reading_session_unknown" },
  );

  session.choose(one, "readerSession");
  await settled();
  expect(unknownSession.value).toEqual({ readerId: reader, readingSessionId: one });

  shown.value = false;
  session.choose(one, "readerSession");
  expect(unknownSession.value).toBeNull();
  await settled();
  expect(asked).toEqual([one, one]);
  expect(session.notice.value).not.toBe("readerReadingOffline");

  known = true;
  shown.value = false;
  session.choose(one, "readerSession");
  await settled();
  expect(session.shown.value).not.toBeNull();
});
