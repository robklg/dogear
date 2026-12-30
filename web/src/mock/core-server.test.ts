// One suite of scenarios on both stand-ins of the core server: the fake core
// server of the tests and the mock household of `make run-web`. Each scenario
// goes through the port of the logic, so it also checks how each stand-in
// turns the answer of the core server into an `Answer`.
import { describe, expect, test } from "vitest";

import * as api from "../api";
import type { Api, Answer, Photo } from "../logic/ports";
import type { Skill } from "../logic/skills";
import { fakeCoreServer, fakeStorage, PASSWORD } from "../test/fakes";
import { mockApi } from "../test/setup";
import {
  AUTHOR_MAX_LENGTH,
  BOOK_PAGE_COUNT_MAX,
  BOOK_TITLE_MAX_LENGTH,
  createCoreServer,
  EMPTY_HOUSEHOLD,
  OUTAGE_RECOGNITION,
  OUTAGE_SEARCH,
  PHOTO_MAX_BYTES,
  SEARCH_MAX_LENGTH,
  SUMMARY_MAX_LENGTH,
  type Household,
} from "./core-server";
import { mockHouseholdHandlers } from "./household";
import type { LanguageCode } from "../logic/languages";
import { knownLanguage } from "./language";
import { collectionOf, type WithWords } from "./words";

/** A language that no code of ISO 639-1 names, as a request from outside the app may hold. */
function unchecked(text: string): LanguageCode {
  return text as LanguageCode;
}

const bookworm = { id: "00000000-0000-4000-8000-00000000000a", name: "bookworm", role: "reader", bookLanguages: [], tier: "navigator", goals: [] } as const;
const storyteller = { id: "00000000-0000-4000-8000-00000000000c", name: "storyteller", role: "parent", bookLanguages: [], tier: "navigator", goals: [] } as const;

const owl = { id: "00000000-0000-4000-8000-00000000000d", name: "owl", role: "reader", bookLanguages: [], tier: "navigator", goals: [] } as const;

const first = "00000000-0000-4000-8000-000000000001";
const second = "00000000-0000-4000-8000-000000000002";
const unknownBook ="00000000-0000-4000-8000-0000000000ff";
const startedAt = "2026-03-14T16:00:00.000Z";
const stoppedAt = "2026-03-14T16:20:00.000Z";
const writtenAt = "2026-03-14T16:25:00.000Z";
const later = "2026-03-14T16:30:00.000Z";
const summary = { text: "A fox outwits a crow.", writtenAt };

interface StandIn {
  readonly name: string;
  /** A new household without books, on which no account is signed in. */
  readonly open: () => Api;
}

const standIns: readonly StandIn[] = [
  { name: "the fake core server", open: () => fakeCoreServer([bookworm, storyteller, owl]) },
  {
    name: "the mock household",
    open: () => {
      mockApi.use(...mockHouseholdHandlers(fakeStorage()));
      return api;
    },
  },
];

function rejected(code: string): { readonly kind: "rejected"; readonly code: string } {
  return { kind: "rejected", code };
}

const JPEG_START = [0xff, 0xd8, 0xff, 0xe0];
const GIF_START = [0x47, 0x49, 0x46, 0x38];

/** A photo of this many bytes that starts as a file of the format does. */
function photoOf(size: number, start: readonly number[] = JPEG_START, mediaType: Photo["mediaType"] = "image/jpeg"): Photo {
  const bytes = new Uint8Array(size);
  bytes.set(start);
  return { bytes, mediaType };
}

const notSignedIn = { kind: "notSignedIn" } as const;
const confirmed = { kind: "confirmed" } as const;

async function dataOf<Data>(answer: Promise<Answer<Data>>): Promise<Data> {
  const settled = await answer;
  if (settled.kind !== "confirmed") {
    throw new Error(`The stand-in answered ${settled.kind}.`);
  }
  return settled.data;
}

describe.each(standIns)("$name", ({ open }) => {
  /** A household in which bookworm is signed in and has added one book. */
  async function signedInWithBook(): Promise<{ readonly server: Api; readonly bookId: string }> {
    const server = open();
    await dataOf(server.signIn({ name: bookworm.name, password: PASSWORD }));
    const book = await dataOf(server.addBook({ title: "The Fox and the Crow", language: knownLanguage("en") }));
    return { server, bookId: book.id };
  }

  async function reading(): Promise<{ readonly server: Api; readonly bookId: string }> {
    const made = await signedInWithBook();
    await dataOf(made.server.startReadingSession(first, { bookId: made.bookId, startedAt }));
    return made;
  }

  async function awaitingSummary(): Promise<Api> {
    const { server } = await reading();
    await dataOf(server.stopReading(first, { stoppedAt }));
    return server;
  }

  test("the core flow: a reader signs in, adds a book, completes a reading session with a summary and gets its assessment", async () => {
    const server = open();

    expect(await server.signIn({ name: bookworm.name, password: PASSWORD })).toMatchObject({
      kind: "confirmed",
      data: { name: bookworm.name },
    });
    const book = await dataOf(server.addBook({ title: "The Fox and the Crow", language: knownLanguage("en"), pageCount: 48 }));
    expect(book).toMatchObject({ title: "The Fox and the Crow", language: knownLanguage("en"), pageCount: 48 });
    expect(await server.listBooks()).toEqual({ kind: "confirmed", data: [book] });
    expect(await server.startReadingSession(first, { bookId: book.id, startedAt })).toMatchObject(confirmed);
    expect(await dataOf(server.getReadingSession(first))).toMatchObject({ state: "reading" });
    expect(await server.stopReading(first, { stoppedAt })).toMatchObject(confirmed);
    expect(await dataOf(server.getReadingSession(first))).toMatchObject({ state: "awaiting_summary" });
    expect(await server.submitSummary(first, summary)).toMatchObject(confirmed);

    // The questions follow once the pages are complete, some time after the hand-in.
    const handedIn = { state: "completed", questionsAwaited: true, score: { unit: "points", amount: 55 } };
    expect(await dataOf(server.getReadingSession(first))).toMatchObject(handedIn);
    expect(await server.scanPages(first, second, photoOf(100), stoppedAt)).toMatchObject(confirmed);
    expect(await server.requestAssessment(first, { language: "en" })).toMatchObject(confirmed);
    await server.getReadingSession(first);
    const { questions = [] } = await dataOf(server.getReadingSession(first));
    const [one] = questions;

    expect(questions).toHaveLength(3);
    expect(await server.answerQuestion(first, one?.id ?? "", { option: 0 })).toMatchObject(confirmed);
    expect(await server.answerQuestion(first, one?.id ?? "", { option: 0 })).toMatchObject(confirmed);
    expect(await server.answerQuestion(first, one?.id ?? "", { option: 1 })).toMatchObject({
      code: "question_answered",
    });
    expect(await server.answerQuestion(first, "other", { option: 0 })).toMatchObject({ code: "question_unknown" });
  });

  /** A handed-in reading session with a page, the goals and, unless it is blank, a summary, once assessed. */
  async function assessed(goals: readonly Skill[], written = true): Promise<Api> {
    const { server, bookId } = await signedInWithBook();
    await dataOf(server.startReadingSession(first, { bookId, startedAt, goals }));
    await dataOf(server.stopReading(first, { stoppedAt }));
    await (written
      ? dataOf(server.submitSummary(first, summary))
      : dataOf(server.completeWithoutSummary(first, { completedAt: writtenAt })));
    await dataOf(server.scanPages(first, second, photoOf(100), stoppedAt));
    await dataOf(server.requestAssessment(first, { language: "en" }));
    await server.getReadingSession(first);
    return server;
  }

  async function answerAll(server: Api, questions: readonly { readonly id: string; readonly rightOption: number }[]): Promise<void> {
    for (const { id, rightOption } of questions) {
      await dataOf(server.answerQuestion(first, id, { option: rightOption }));
    }
  }

  test("SCORE-002 twenty minutes, a summary and four right answers of five earn 64 dog-ears, and the balance is their sum", async () => {
    const server = await assessed(["comprehension"]);
    const { questions = [], inferentialQuestions = [] } = await dataOf(server.getReadingSession(first));
    const [one, two, three] = questions;
    await answerAll(server, [one, two].flatMap((question) => question ?? []));
    await dataOf(server.answerQuestion(first, three?.id ?? "", { option: 0 }));
    await answerAll(server, inferentialQuestions);

    const { earned } = await dataOf(server.getReadingSession(first));

    expect(earned).toEqual({
      points: 64,
      parts: [
        { key: "reading", points: 40 },
        { key: "summary", points: 15 },
        { key: "inferential_questions", points: 5 },
        { key: "right_answers", points: 4 },
      ],
    });
    expect((await dataOf(server.listBookmarks()))[0]?.earned).toEqual(earned);
    const streak = { days: 1, lastDay: "2026-03-14" };
    expect(await server.getBalance()).toEqual({ kind: "confirmed", data: { points: 64, streak } });
  });

  test("SCORE-003 two reading sessions of one day share the limit, the earlier start first", async () => {
    const { server, bookId } = await signedInWithBook();
    expect(await server.getBalance()).toEqual({ kind: "confirmed", data: { points: 0 } });
    const read = async (id: string, from: string, to: string): Promise<void> => {
      await dataOf(server.startReadingSession(id, { bookId, startedAt: from }));
      await dataOf(server.stopReading(id, { stoppedAt: to }));
      await dataOf(server.completeWithoutSummary(id, { completedAt: to }));
    };
    await read(first, startedAt, stoppedAt);
    await read(second, later, "2026-03-14T16:50:00.000Z");

    expect((await dataOf(server.getReadingSession(second))).earned).toEqual({
      points: 20,
      parts: [{ key: "reading", points: 20, limited: true }],
    });
    expect((await dataOf(server.getReadingSession(first))).earned).toEqual({
      points: 40,
      parts: [{ key: "reading", points: 40 }],
    });
    const streak = { days: 1, lastDay: "2026-03-14" };
    expect(await server.getBalance()).toEqual({ kind: "confirmed", data: { points: 60, streak } });
  });

  test("SCORE-003 a reading session under a minute after the limit of the day is not marked as limited", async () => {
    const { server, bookId } = await signedInWithBook();
    const read = async (id: string, from: string, to: string): Promise<void> => {
      await dataOf(server.startReadingSession(id, { bookId, startedAt: from }));
      await dataOf(server.stopReading(id, { stoppedAt: to }));
      await dataOf(server.completeWithoutSummary(id, { completedAt: to }));
    };
    await read(first, startedAt, "2026-03-14T16:45:00.000Z");
    await read(second, "2026-03-14T17:00:00.000Z", "2026-03-14T17:00:30.000Z");
    await dataOf(server.scanPages(second, "00000000-0000-4000-8000-000000000003", photoOf(100), "2026-03-14T17:00:30.000Z"));
    await dataOf(server.requestAssessment(second, { language: "en" }));

    expect((await dataOf(server.getReadingSession(second))).earned).toEqual({
      points: 0,
      parts: [{ key: "reading", points: 0 }],
    });
  });

  /** Read and hand in without a summary, from 16:00 UTC on the day of March unless a time is given. */
  async function readOn(server: Api, bookId: string, id: string, day: number, minutes: number, at = "16:00"): Promise<void> {
    const from = `2026-03-${String(day)}T${at}:00.000Z`;
    const to = new Date(Date.parse(from) + minutes * 60_000).toISOString();
    await dataOf(server.startReadingSession(id, { bookId, startedAt: from }));
    await dataOf(server.stopReading(id, { stoppedAt: to }));
    await dataOf(server.completeWithoutSummary(id, { completedAt: to }));
    // No photo is to come, so the reading time is told.
    await dataOf(server.requestAssessment(id, { language: "en" }));
  }

  async function earnedBy(server: Api, id: string): Promise<unknown> {
    return (await dataOf(server.getReadingSession(id))).earned;
  }

  const third = "00000000-0000-4000-8000-000000000003";

  const fourth = "00000000-0000-4000-8000-000000000004";

  test("STREAK-001 two reading sessions of 8 minutes make a streak day together", async () => {
    const { server, bookId } = await signedInWithBook();
    await readOn(server, bookId, first, 13, 20);
    await readOn(server, bookId, second, 14, 8, "12:00");
    await readOn(server, bookId, third, 14, 8);

    expect(await earnedBy(server, third)).toEqual({
      points: 21,
      parts: [{ key: "reading", points: 16 }, { key: "streak", points: 5 }],
    });
    expect(await server.getBalance()).toEqual({
      kind: "confirmed",
      data: { points: 77, streak: { days: 2, lastDay: "2026-03-14" } },
    });
  });

  const interval = (from: string, to?: string) => ({
    startedAt: `2026-03-14T${from}:00.000Z`,
    ...(to === undefined ? {} : { stoppedAt: `2026-03-14T${to}:00.000Z` }),
  });
  const two = [interval("16:00", "16:10"), interval("16:15", "16:20")];

  test("SES-017 the core server keeps the union of the lists, and a repeat changes nothing", async () => {
    const { server } = await reading();
    expect(await server.recordTimer(first, two)).toMatchObject(confirmed);
    const recorded = await dataOf(server.getReadingSession(first));
    expect(recorded).toMatchObject({ state: "awaiting_summary" });
    expect(recorded.intervals).toHaveLength(2);
    // The same list, and an older one of which the last interval still runs.
    await dataOf(server.recordTimer(first, two));
    await dataOf(server.recordTimer(first, [interval("16:00")]));
    expect(await dataOf(server.getReadingSession(first))).toEqual(recorded);

    // Another device read at overlapping times: the time counts once, and touching intervals stay two.
    await dataOf(
      server.recordTimer(first, [interval("16:00", "16:12"), interval("16:14", "16:20"), interval("16:20", "16:25")]),
    );
    const merged = await dataOf(server.getReadingSession(first));
    expect(merged.intervals).toHaveLength(3);
    expect(merged.stoppedAt && Date.parse(merged.stoppedAt)).toBe(Date.parse("2026-03-14T16:25:00.000Z"));
  });

  test("SES-001 the timer runs while the reader reads on, and a stop ends it", async () => {
    const { server } = await reading();
    await dataOf(server.recordTimer(first, [interval("16:00", "16:10"), interval("16:15")]));
    const running = await dataOf(server.getReadingSession(first));
    expect(running.state).toBe("reading");
    expect(running.stoppedAt).toBeUndefined();
    // A repeat of an earlier stop changes nothing.
    await dataOf(server.stopReading(first, { stoppedAt: "2026-03-14T16:10:00.000Z" }));
    expect((await dataOf(server.getReadingSession(first))).state).toBe("reading");
    // A stop from before the timer was started again is outdated, and the app takes that as done.
    expect(await server.stopReading(first, { stoppedAt: "2026-03-14T16:14:00.000Z" })).toEqual(
      rejected("reading_session_not_reading"),
    );
    expect(await server.stopReading(first, { stoppedAt: "2026-03-14T15:59:00.000Z" })).toEqual(
      rejected("reading_session_stopped_before_start"),
    );

    await dataOf(server.stopReading(first, { stoppedAt: "2026-03-14T16:20:00.000Z" }));
    expect(await dataOf(server.getReadingSession(first))).toMatchObject({ state: "awaiting_summary" });
  });

  test("SES-002 a list out of order is refused", async () => {
    const { server } = await reading();
    for (const given of [
      [interval("16:01", "16:10")],
      [interval("16:00", "15:59")],
      [interval("16:00", "16:10"), interval("16:09", "16:20")],
      [interval("16:00"), interval("16:15", "16:20")],
    ]) {
      expect(await server.recordTimer(first, given)).toEqual(rejected("reading_intervals_out_of_order"));
    }
    expect(await server.recordTimer(second, two)).toEqual(rejected("reading_session_unknown"));
    await dataOf(server.submitSummary(first, { ...summary, intervals: [interval("16:00", "16:20")] }));
    expect(await server.recordTimer(first, two)).toEqual(rejected("reading_session_completed"));
  });

  test("SES-018 a hand-in with intervals stores them and ends a running timer", async () => {
    const { server } = await reading();
    const handedIn = { ...summary, intervals: [...two, interval("16:22")] };

    // A refused hand-in stores no interval.
    expect(await server.submitSummary(first, { ...handedIn, text: " " })).toEqual(rejected("summary_blank"));
    expect((await dataOf(server.getReadingSession(first))).intervals).toBeUndefined();
    await dataOf(server.submitSummary(first, handedIn));

    const completed = await dataOf(server.getReadingSession(first));
    expect(completed.state).toBe("completed");
    expect(completed.intervals).toHaveLength(2);
    // A repeat is answered with the recorded state.
    expect(await server.submitSummary(first, handedIn)).toMatchObject(confirmed);
  });

  test("STAT-012 an ended interval counts for its day at once, and a running one not", async () => {
    const { server, bookId } = await signedInWithBook();
    expect(await server.listDaysRead()).toEqual({ kind: "confirmed", data: [] });
    await dataOf(server.startReadingSession(first, { bookId, startedAt }));
    expect(await dataOf(server.listDaysRead())).toEqual([]);

    await dataOf(
      server.recordTimer(first, [
        interval("16:00", "16:10"),
        { startedAt: "2026-03-15T16:00:00.000Z", stoppedAt: "2026-03-15T16:12:00.000Z" },
        { startedAt: "2026-03-15T17:00:00.000Z" },
      ]),
    );

    expect(await dataOf(server.listDaysRead())).toEqual([
      { day: "2026-03-14", minutes: 10 },
      { day: "2026-03-15", minutes: 12 },
    ]);
    expect(await dataOf(server.getStatistics())).toEqual([]);
  });

  test("STREAK-001 SES-020 an ended interval of 15 minutes is a streak day before the hand-in", async () => {
    const { server, bookId } = await signedInWithBook();
    await readOn(server, bookId, first, 13, 20);
    await dataOf(server.startReadingSession(second, { bookId, startedAt }));
    await dataOf(server.stopReading(second, { stoppedAt }));

    expect(await dataOf(server.getBalance())).toEqual({ points: 40, streak: { days: 2, lastDay: "2026-03-14" } });
    await dataOf(server.discardReadingSession(second));
    expect(await dataOf(server.getBalance())).toEqual({ points: 40, streak: { days: 1, lastDay: "2026-03-13" } });
  });

  test("SCORE-007 a reading session that is not handed in takes the five points from no other", async () => {
    const { server, bookId } = await signedInWithBook();
    await readOn(server, bookId, first, 13, 20);
    // Unfinished, and started before the other one of the day.
    await dataOf(server.startReadingSession(second, { bookId, startedAt: "2026-03-14T09:00:00.000Z" }));
    await dataOf(server.stopReading(second, { stoppedAt: "2026-03-14T09:20:00.000Z" }));
    await readOn(server, bookId, third, 14, 20);

    expect(await earnedBy(server, third)).toEqual({
      points: 45,
      parts: [{ key: "reading", points: 40 }, { key: "streak", points: 5 }],
    });
  });

  test("SCORE-005 SCORE-007 a hand-in that waits for its reading time takes the five points from no other", async () => {
    const { server, bookId } = await signedInWithBook();
    await readOn(server, bookId, first, 13, 20);
    await dataOf(server.startReadingSession(second, { bookId, startedAt: "2026-03-14T09:00:00.000Z" }));
    await dataOf(server.stopReading(second, { stoppedAt: "2026-03-14T09:20:00.000Z" }));
    await readOn(server, bookId, third, 14, 20);
    // Handed in, and a photo can still come.
    await dataOf(server.completeWithoutSummary(second, { completedAt: "2026-03-14T18:00:00.000Z" }));

    // The other one counts first for the limit of the day, and the five points stay.
    expect(await earnedBy(server, third)).toEqual({
      points: 25,
      parts: [{ key: "reading", points: 20, limited: true }, { key: "streak", points: 5 }],
    });
  });

  test("SES-015 the day of a running interval holds when its stop arrives from another time zone", async () => {
    const { server } = await reading();
    const before = interval("16:00", "16:10");
    await dataOf(server.recordTimer(first, [before, { startedAt: "2026-03-14T23:30:00+01:00" }]));
    await dataOf(
      server.recordTimer(first, [
        before,
        { startedAt: "2026-03-15T00:30:00+02:00", stoppedAt: "2026-03-15T00:50:00+02:00" },
      ]),
    );

    expect(await dataOf(server.listDaysRead())).toEqual([{ day: "2026-03-14", minutes: 30 }]);
  });

  test("SCORE-003 SCORE-007 a reading session over two days earns for each day", async () => {
    const { server, bookId } = await signedInWithBook();
    await readOn(server, bookId, first, 12, 20);
    await dataOf(server.startReadingSession(second, { bookId, startedAt: "2026-03-13T16:00:00.000Z" }));
    const intervals = [
      { startedAt: "2026-03-13T16:00:00.000Z", stoppedAt: "2026-03-13T16:40:00.000Z" },
      { startedAt: "2026-03-14T16:00:00.000Z", stoppedAt: "2026-03-14T16:20:00.000Z" },
    ];
    await dataOf(server.completeWithoutSummary(second, { completedAt: "2026-03-14T16:20:00.000Z", intervals }));
    // Without a photo to come the reading time is told.
    await dataOf(server.requestAssessment(second, { language: "en" }));

    expect(await earnedBy(server, second)).toEqual({
      points: 110,
      parts: [{ key: "reading", points: 100, limited: true }, { key: "streak", points: 10 }],
    });
  });

  test("SES-010 a stated time is at most that of the timer, without the pause", async () => {
    const { server } = await reading();
    await dataOf(server.completeWithoutSummary(first, { completedAt: later, intervals: two }));

    expect(await server.stateReadingTime(first, { minutes: 16 })).toEqual(rejected("reading_time_too_long"));
    expect(await server.stateReadingTime(first, { minutes: 15 })).toMatchObject(confirmed);
    expect(await dataOf(server.listBookmarks())).toMatchObject([{ timerMinutes: 15 }]);
  });

  test("SCORE-007 the first reading session of 15 minutes on a second day earns five more", async () => {
    const { server, bookId } = await signedInWithBook();
    await readOn(server, bookId, first, 13, 20);
    await readOn(server, bookId, second, 14, 8, "12:00");
    await readOn(server, bookId, third, 14, 15);
    await readOn(server, bookId, fourth, 14, 15, "18:00");

    expect(await earnedBy(server, first)).toEqual({ points: 40, parts: [{ key: "reading", points: 40 }] });
    expect(await earnedBy(server, second)).toEqual({ points: 16, parts: [{ key: "reading", points: 16 }] });
    expect(await earnedBy(server, third)).toEqual({
      points: 35,
      parts: [{ key: "reading", points: 30 }, { key: "streak", points: 5 }],
    });
    expect(await earnedBy(server, fourth)).toEqual({
      points: 14,
      parts: [{ key: "reading", points: 14, limited: true }],
    });
    expect(await server.getBalance()).toEqual({
      kind: "confirmed",
      data: { points: 105,streak: { days: 2, lastDay: "2026-03-14" } },
    });
  });

  test("STREAK-001 a day under 15 minutes ends a streak, and the day after a gap earns no extra", async () => {
    const { server, bookId } = await signedInWithBook();
    await readOn(server, bookId, first, 12, 20);
    await readOn(server, bookId, second, 13, 14);
    await readOn(server, bookId, third, 14, 20);

    expect(await earnedBy(server, third)).toEqual({ points: 40, parts: [{ key: "reading", points: 40 }] });
    expect(await server.getBalance()).toEqual({
      kind: "confirmed",
      data: { points: 108, streak: { days: 1, lastDay: "2026-03-14" } },
    });
  });

  test("SCORE-007 a reading session that arrives late joins two streaks", async () => {
    const { server, bookId } = await signedInWithBook();
    await readOn(server, bookId, first, 12, 20);
    await readOn(server, bookId, third, 14, 20);
    await readOn(server, bookId, second, 13, 20);

    expect(await earnedBy(server, third)).toEqual({
      points: 45,
      parts: [{ key: "reading", points: 40 }, { key: "streak", points: 5 }],
    });
    expect(await server.getBalance()).toEqual({
      kind: "confirmed",
      data: { points: 130, streak: { days: 3, lastDay: "2026-03-14" } },
    });
  });

  /** A reading session with the goal vocabulary and a page, handed in with these words, once assessed. */
  async function readForWords(
    server: Api,
    bookId: string,
    id: string,
    day: string,
    words: readonly string[],
  ): Promise<void> {
    const at = (time: string): string => `${day}T${time}:00.000Z`;
    await dataOf(server.startReadingSession(id, { bookId, startedAt: at("16:00"), goals: ["vocabulary"] }));
    await dataOf(server.stopReading(id, { stoppedAt: at("16:20") }));
    await dataOf(
      server.completeWithoutSummary(id, {
        completedAt: at("16:25"),
        unknownWords: words.map((text) => ({ text, way: "typed" as const })),
      }),
    );
    await dataOf(server.scanPages(id, id, photoOf(100), at("16:20")));
    await dataOf(server.requestAssessment(id, { language: "en" }));
    await server.getReadingSession(id);
  }

  test("WORD-001 a hand-in keeps five different words, and a word question earns as any other", async () => {
    const { server, bookId } = await signedInWithBook();
    const words = ["beak", "Beak", "perched", "morsel", "glossy", "cunning", "flattery"];

    await readForWords(server, bookId, first, "2026-03-14", words);

    const { wordQuestions = [], questions = [] } = await dataOf(server.getReadingSession(first));
    expect(wordQuestions.map(({ word }) => word)).toEqual(["beak", "perched", "morsel", "glossy", "cunning"]);
    for (const { id, rightOption } of [...questions, ...wordQuestions]) {
      await dataOf(server.answerQuestion(first, id, { option: rightOption }));
    }
    const answered = await dataOf(server.getReadingSession(first));
    expect(answered).toMatchObject({ score: { understanding: 100 } });
    expect(answered.earned?.parts).toContainEqual({ key: "unknown_words", points: 5 });
    expect(answered.earned?.parts).toContainEqual({ key: "right_answers", points: 8 });
    expect(await dataOf(server.listUnknownWords(1))).toMatchObject({ total: 5, learned: 0 });
  });

  test("SES-016 a finished book counts its days and words learned later, of the reading since the finish before", async () => {
    const { server, bookId } = await signedInWithBook();
    const listed = async () => (await dataOf(server.listFinishedBooks()))[0]?.statistics ?? [];
    await readForWords(server, bookId, first, "2026-03-14", ["beak", "Beak"]);
    await dataOf(server.finishBook(bookId, { finishedAt: "2026-03-14T17:00:00.000Z" }));
    expect((await listed()).map(({ key }) => key)).not.toContain("words_learned");

    // The word is asked again in a reading session of another book.
    const other = await dataOf(server.addBook({ title: "The Lion and the Mouse", language: knownLanguage("en") }));
    await readForWords(server, other.id, second, "2026-03-15", []);
    for (const { id, rightOption } of (await dataOf(server.getReadingSession(second))).wordQuestions ?? []) {
      await dataOf(server.answerQuestion(second, id, { option: rightOption }));
    }

    expect(await listed()).toContainEqual({ key: "words_learned", value: 1 });
    expect(await listed()).toContainEqual({ key: "days_read", value: 1 });

    const third = "00000000-0000-4000-8000-000000000003";
    await readForWords(server, bookId, third, "2026-03-16", []);
    await dataOf(server.finishBook(bookId, { finishedAt: "2026-03-16T17:00:00.000Z" }));
    const again = await listed();
    expect(again).toContainEqual({ key: "reading_sessions", value: 1 });
    expect(again).toContainEqual({ key: "days_read", value: 1 });
    expect(again.map(({ key }) => key)).not.toContain("words_learned");
  });

  test("WORD-006 the suggestions are those of a reading session with the goal and a page", async () => {
    const { server, bookId } = await signedInWithBook();
    await dataOf(server.startReadingSession(first, { bookId, startedAt, goals: ["vocabulary"] }));
    await dataOf(server.stopReading(first, { stoppedAt }));
    expect(await dataOf(server.suggestWords(first))).toEqual({ underlined: [], suggested: [] });

    await dataOf(server.scanPages(first, second, photoOf(100), stoppedAt));

    expect(await dataOf(server.suggestWords(first))).toEqual({
      underlined: ["beak"],
      suggested: ["flattery", "perched"],
    });
    expect(await server.suggestWords(second)).toEqual(rejected("reading_session_unknown"));
  });

  test("WORD-017 a word that no page holds is asked without a sentence, again a day later, and can be learned", async () => {
    const { server, bookId } = await signedInWithBook();
    await readForWords(server, bookId, first, "2026-03-14", ["lantern"]);
    const [asked] = (await dataOf(server.getReadingSession(first))).wordQuestions ?? [];
    expect(asked).toMatchObject({ word: "lantern", quote: "", askedAgain: false });
    expect(asked).not.toHaveProperty("page");
    const [listed] = (await dataOf(server.listUnknownWords(1))).words;
    expect(listed).toMatchObject({ text: "lantern", explanation: asked?.explanation });
    expect(listed).not.toHaveProperty("quote");
    expect(listed).not.toHaveProperty("page");

    await readForWords(server, bookId, second, "2026-03-15", []);
    const { wordQuestions = [] } = await dataOf(server.getReadingSession(second));
    expect(wordQuestions).toMatchObject([{ word: "lantern", quote: "", askedAgain: true }]);
    for (const { id, rightOption } of wordQuestions) {
      await dataOf(server.answerQuestion(second, id, { option: rightOption }));
    }

    expect(await dataOf(server.listUnknownWords(1))).toMatchObject({ total: 1, learned: 1 });
  });

  test("WORD-004 a word is asked again a day later, counts as learned and is forgotten with its book", async () => {
    const { server, bookId } = await signedInWithBook();
    await readForWords(server, bookId, first, "2026-03-14", ["beak"]);
    const other = await dataOf(server.addBook({ title: "The Lion and the Mouse", language: knownLanguage("en") }));
    await readForWords(server, other.id, second, "2026-03-15", []);
    const { wordQuestions = [] } = await dataOf(server.getReadingSession(second));
    expect(wordQuestions).toMatchObject([{ word: "beak", askedAgain: true, bookId }]);

    for (const { id, rightOption } of wordQuestions) {
      await dataOf(server.answerQuestion(second, id, { option: rightOption }));
    }

    expect(await dataOf(server.listUnknownWords(1))).toMatchObject({ total: 1, learned: 1 });
    const statistics = await dataOf(server.getStatistics());
    expect(statistics.at(-1)?.statistics).toContainEqual({ key: "words_learned", value: 1 });
    await dataOf(server.deleteBook(bookId));
    const [kept] = (await dataOf(server.getReadingSession(second))).wordQuestions ?? [];
    expect(kept).not.toHaveProperty("word");
    expect(kept).not.toHaveProperty("explanation");
    expect(await dataOf(server.listUnknownWords(1))).toMatchObject({ total: 0, learned: 0 });
  });

  test("QUIZ-005 a reading session with the goal comprehension has inferential questions after the basic ones", async () => {
    const without = await dataOf((await assessed(["vocabulary"])).getReadingSession(first));

    expect(without.questions).toHaveLength(3);
    expect(without).not.toHaveProperty("inferentialQuestions");
  });

  test("SCORE-001 the understanding comes from the basic questions, and the findings after the last answer", async () => {
    const server = await assessed(["comprehension"]);
    const { questions = [], inferentialQuestions = [] } = await dataOf(server.getReadingSession(first));
    expect([questions.length, inferentialQuestions.length]).toEqual([3, 2]);

    await answerAll(server, questions);
    const open = await dataOf(server.getReadingSession(first));
    expect(open).toMatchObject({ score: { understanding: 100 } });
    expect(open).not.toHaveProperty("summaryFindings");

    const [why, feel] = inferentialQuestions;
    await answerAll(server, why === undefined ? [] : [why]);
    await dataOf(server.answerQuestion(first, feel?.id ?? "", { option: 1 }));
    const answered = await dataOf(server.getReadingSession(first));

    expect(answered).toMatchObject({ score: { understanding: 100 } });
    expect(answered.summaryFindings?.map(({ kind }) => kind)).toEqual(["misunderstanding", "missing"]);
  });

  test("QUIZ-006 a reading session without a summary has no findings", async () => {
    const server = await assessed(["comprehension"], false);
    const { questions = [], inferentialQuestions = [] } = await dataOf(server.getReadingSession(first));
    await answerAll(server, [...questions, ...inferentialQuestions]);

    expect(await dataOf(server.getReadingSession(first))).not.toHaveProperty("summaryFindings");
  });

  test("every operation but the sign-in and the sign-out is answered 'not signed in' without a sign-in", async () => {
    const { server, bookId } = await reading();

    await server.signOut();

    expect(await server.getAccount()).toEqual(notSignedIn);
    expect(await server.listBooks()).toEqual(notSignedIn);
    expect(await server.addBook({ title: "The Fox and the Crow", language: knownLanguage("en") })).toEqual(notSignedIn);
    expect(await server.startReadingSession(first, { bookId, startedAt })).toEqual(notSignedIn);
    expect(await server.stopReading(first, { stoppedAt })).toEqual(notSignedIn);
    expect(await server.submitSummary(first, summary)).toEqual(notSignedIn);
    expect(await server.getReadingSession(first)).toEqual(notSignedIn);
  });

  test("BOOK-016 a book and a reading session are those of their account", async () => {
    const { server, bookId } = await reading();

    await dataOf(server.signIn({ name: owl.name, password: PASSWORD }));

    expect(await server.listBooks()).toEqual({ kind: "confirmed", data: [] });
    expect(await server.getReadingSession(first)).toEqual(rejected("reading_session_unknown"));
    expect(await server.stopReading(first, { stoppedAt })).toEqual(rejected("reading_session_unknown"));
    expect(await server.submitSummary(first, summary)).toEqual(rejected("reading_session_unknown"));
    expect(await server.startReadingSession(first, { bookId, startedAt })).toEqual(rejected("book_unknown"));
    expect(await server.deleteBook(bookId)).toEqual(rejected("book_unknown"));
  });

  test("SES-011 the book progress counts what was handed in since the last finish", async () => {
    const { server, bookId } = await signedInWithBook();
    const nothing = [
      { key: "reading_sessions", value: 0 },
      { key: "reading_minutes", value: 0 },
      { key: "pages", value: 0 },
    ];
    expect(await server.getBookProgress(bookId)).toEqual({ kind: "confirmed", data: nothing });

    await dataOf(server.startReadingSession(first, { bookId, startedAt }));
    await dataOf(server.stopReading(first, { stoppedAt }));
    // An unfinished reading session does not count.
    expect(await server.getBookProgress(bookId)).toEqual({ kind: "confirmed", data: nothing });

    await dataOf(server.scanPages(first, second, photoOf(100), stoppedAt));
    await dataOf(server.submitSummary(first, summary));
    const read = [
      { key: "reading_sessions", value: 1 },
      { key: "reading_minutes", value: 20 },
      { key: "pages", value: 1 },
      { key: "points", value: 55 },
      { key: "days_read", value: 1 },
      { key: "average_pages", value: 1 },
    ];
    expect(await server.getBookProgress(bookId)).toEqual({ kind: "confirmed", data: read });

    // One that stopped at the moment of the finish counts, and one that stopped before it does not.
    await dataOf(server.finishBook(bookId, { finishedAt: stoppedAt }));
    expect(await server.getBookProgress(bookId)).toEqual({ kind: "confirmed", data: read });
    await dataOf(server.finishBook(bookId, { finishedAt: later }));
    expect(await server.getBookProgress(bookId)).toEqual({ kind: "confirmed", data: nothing });
  });

  test("SES-012 SES-013 a finished book has the statistics of the reading before its finish, until the next hand-in", async () => {
    const { server, bookId } = await signedInWithBook();
    expect(await server.listFinishedBooks()).toEqual({ kind: "confirmed", data: [] });

    // Without a reading session there is nothing to count.
    await dataOf(server.finishBook(bookId, { finishedAt: startedAt }));
    expect(await server.listFinishedBooks()).toEqual({
      kind: "confirmed",
      data: [{ bookId, finishedAt: startedAt, statistics: [] }],
    });

    await dataOf(server.startReadingSession(first, { bookId, startedAt }));
    await dataOf(server.stopReading(first, { stoppedAt }));
    await dataOf(server.scanPages(first, second, photoOf(100), stoppedAt));
    await dataOf(server.submitSummary(first, summary));
    // It stopped after the finish, so the book is read again.
    expect(await server.listFinishedBooks()).toEqual({ kind: "confirmed", data: [] });

    const statistics = [
      { key: "reading_sessions", value: 1 },
      { key: "reading_minutes", value: 20 },
      { key: "pages", value: 1 },
      { key: "points", value: 55 },
      { key: "days_read", value: 1 },
      { key: "average_pages", value: 1 },
    ];
    await dataOf(server.finishBook(bookId, { finishedAt: later }));
    expect(await server.listFinishedBooks()).toEqual({
      kind: "confirmed",
      data: [{ bookId, finishedAt: later, statistics }],
    });

    // A finish that is recorded twice does not empty them.
    await dataOf(server.finishBook(bookId, { finishedAt: "2026-03-15T09:00:00.000Z" }));
    expect(await server.listFinishedBooks()).toEqual({
      kind: "confirmed",
      data: [{ bookId, finishedAt: "2026-03-15T09:00:00.000Z", statistics }],
    });
  });

  test("SES-012 SES-013 the finished books come the one finished last first, for the account that finished them", async () => {
    const { server, bookId } = await signedInWithBook();
    const other = await dataOf(server.addBook({ title: "The Owl", language: knownLanguage("en") }));
    await dataOf(server.finishBook(bookId, { finishedAt: stoppedAt }));
    await dataOf(server.finishBook(other.id, { finishedAt: later }));

    const finished = await dataOf(server.listFinishedBooks());
    expect(finished.map((book) => book.bookId)).toEqual([other.id, bookId]);

    await dataOf(server.signIn({ name: owl.name, password: PASSWORD }));
    expect(await server.listFinishedBooks()).toEqual({ kind: "confirmed", data: [] });
    await server.signOut();
    expect(await server.listFinishedBooks()).toEqual(notSignedIn);
  });

  test("SES-011 a page that two reading sessions share counts once", async () => {
    const { server, bookId } = await signedInWithBook();
    for (const [session, scan] of [
      [first, second],
      ["another-reading-session", "another-photo"],
    ] as const) {
      await dataOf(server.startReadingSession(session, { bookId, startedAt }));
      await dataOf(server.stopReading(session, { stoppedAt }));
      // Every photo here shows the same page.
      await dataOf(server.scanPages(session, scan, photoOf(100), stoppedAt));
      await dataOf(server.submitSummary(session, summary));
    }

    const progress = await dataOf(server.getBookProgress(bookId));

    expect(progress).toContainEqual({ key: "reading_sessions", value: 2 });
    expect(progress).toContainEqual({ key: "pages", value: 1 });
  });

  test("BOOK-016 a reader is told of no other account", async () => {
    const { server } = await signedInWithBook();

    const listed = await dataOf(server.listBooks());

    expect(listed.every((book) => !("belongsTo" in book))).toBe(true);
  });

  test("BOOK-016 the book progress is that of the account that asks, for a book that it sees", async () => {
    const { server, bookId } = await reading();
    await dataOf(server.stopReading(first, { stoppedAt }));
    await dataOf(server.submitSummary(first, summary));

    await dataOf(server.signIn({ name: owl.name, password: PASSWORD }));
    expect(await server.getBookProgress(bookId)).toEqual(rejected("book_unknown"));
    await server.signOut();
    expect(await server.getBookProgress(bookId)).toEqual(notSignedIn);
  });

  test("BOOK-017 a deleted book is gone, and its identifier is not used again", async () => {
    const { server, bookId } = await signedInWithBook();

    expect(await server.deleteBook(bookId)).toMatchObject(confirmed);
    const next = await dataOf(server.addBook({ title: "x", language: knownLanguage("en") }));

    expect(next.id).not.toBe(bookId);
    expect(await server.listBooks()).toEqual({ kind: "confirmed", data: [next] });
  });

  test("a book with a blank title is rejected", async () => {
    const { server, bookId } = await signedInWithBook();

    expect(await server.addBook({ title: "  ", language: knownLanguage("en") })).toEqual(rejected("book_title_blank"));
    expect(await server.listBooks()).toEqual({ kind: "confirmed", data: [expect.objectContaining({ id: bookId })] });
  });

  test("a reading session of a book that the household does not have is rejected", async () => {
    const { server } = await signedInWithBook();

    expect(await server.startReadingSession(first, { bookId: unknownBook, startedAt })).toEqual(
      rejected("book_unknown"),
    );
    expect(await server.getReadingSession(first)).toEqual(rejected("reading_session_unknown"));
  });

  test("a book is checked in the order of the core server: title, language, page count", async () => {
    const { server } = await signedInWithBook();
    const title = "a".repeat(BOOK_TITLE_MAX_LENGTH);

    expect(await server.addBook({ title: title + "a", language: knownLanguage("en") })).toEqual(rejected("book_title_too_long"));
    expect(await server.addBook({ title: ` ${title} `, language: knownLanguage("en") })).toMatchObject(confirmed);
    expect(await server.addBook({ title: title + "a", language: unchecked("dutch"), pageCount: 0 })).toEqual(
      rejected("book_title_too_long"),
    );
    expect(await server.addBook({ title: "x", language: unchecked("dutch"), pageCount: 0 })).toEqual(
      rejected("language_malformed"),
    );
    for (const language of ["", "e", "n1", "en-GB", "\u00f1l", "dut", "xx"]) {
      expect(await server.addBook({ title: "x", language: unchecked(language) })).toEqual(rejected("language_malformed"));
    }
    expect(await dataOf(server.addBook({ title: "x", language: unchecked(" FR ") }))).toMatchObject({ language: knownLanguage("fr") });
    expect(await dataOf(server.addBook({ title: "x", language: knownLanguage("fy") }))).toMatchObject({ language: "fy" });
    for (const pageCount of [-1, 0, BOOK_PAGE_COUNT_MAX + 1]) {
      expect(await server.addBook({ title: "x", language: knownLanguage("en"), pageCount })).toEqual(
        rejected("book_page_count_out_of_range"),
      );
    }
    expect(await server.addBook({ title: "x", language: knownLanguage("en"), pageCount: 1 })).toMatchObject(confirmed);
    expect(await server.addBook({ title: "x", language: knownLanguage("en"), pageCount: BOOK_PAGE_COUNT_MAX })).toMatchObject(
      confirmed,
    );
  });

  test("a book with an author is checked after its title and before its language", async () => {
    const { server } = await signedInWithBook();
    const author = "a".repeat(AUTHOR_MAX_LENGTH);

    expect(await server.addBook({ title: " ", language: unchecked("dutch"), author: author + "a" })).toEqual(
      rejected("book_title_blank"),
    );
    expect(await server.addBook({ title: "x", language: unchecked("dutch"), author: author + "a" })).toEqual(
      rejected("book_author_too_long"),
    );
    expect(await server.addBook({ title: "x", language: unchecked("dutch"), author: ` ${author} ` })).toEqual(
      rejected("language_malformed"),
    );
    expect(await dataOf(server.addBook({ title: "x", language: knownLanguage("en"), author: ` ${author} ` }))).toMatchObject({
      author,
    });
  });

  test("a blank author is no author", async () => {
    const { server } = await signedInWithBook();

    const book = await dataOf(server.addBook({ title: "x", language: knownLanguage("en"), author: "  " }));

    expect(book).not.toHaveProperty("author");
    expect(await dataOf(server.addBook({ title: "x", language: knownLanguage("en"), author: " Aesop " }))).toMatchObject({
      author: "Aesop",
    });
  });

  test("a book added with the cover of a candidate has a cover, and one with an unknown cover has none", async () => {
    const { server } = await signedInWithBook();
    const [candidate] = (await dataOf(server.searchBooks({ text: "fox", page: 1 }))).candidates;
    const coverId = candidate?.coverId ?? "";

    const covered = await dataOf(server.addBook({ title: "x", language: knownLanguage("en"), coverId }));
    const unknown = await dataOf(server.addBook({ title: "x", language: knownLanguage("en"), coverId: "1" }));
    const without = await dataOf(server.addBook({ title: "x", language: knownLanguage("en") }));

    expect([covered.hasCover, unknown.hasCover, without.hasCover]).toEqual([true, false, false]);
    expect(covered).not.toHaveProperty("coverId");
    expect(await dataOf(server.listBooks())).toContainEqual(covered);
  });

  test("a book that is refused is refused before its cover is looked at", async () => {
    const { server } = await signedInWithBook();
    const [candidate] = (await dataOf(server.searchBooks({ text: "fox", page: 1 }))).candidates;
    const coverId = candidate?.coverId ?? "";

    expect(await server.addBook({ title: " ", language: knownLanguage("en"), coverId })).toEqual(
      rejected("book_title_blank"),
    );
    expect(await dataOf(server.listBooks())).toHaveLength(1);
  });

  test("a search for a title or an author gives the candidates with what the catalogue knows", async () => {
    const { server } = await signedInWithBook();

    const { candidates: foxes } = await dataOf(server.searchBooks({ text: "  the FOX ", page: 1 }));

    expect(foxes.map(({ title, author }) => [title, author])).toEqual([
      ["The Fox and the Crow", "Aesop"],
      ["The Fox and the Crow", "Jean de La Fontaine"],
    ]);
    expect(foxes[0]).toMatchObject({
      authors: ["Aesop"],
      language: knownLanguage("en"),
      publisher: "Athenaeum",
      year: 2012,
      pageCount: 48,
      otherPageCounts: [52],
    });
    expect(foxes[0]?.coverId).toMatch(/^\d{1,12}$/);
    expect(foxes[1]).toEqual({
      title: "The Fox and the Crow",
      author: "Jean de La Fontaine",
      authors: ["Jean de La Fontaine"],
      language: knownLanguage("fr"),
      year: 1668,
      otherPageCounts: [],
    });
    const aesop = await dataOf(server.searchBooks({ text: "aesop", page: 1 }));
    expect(aesop.candidates.map(({ title }) => title)).toEqual(["The Fox and the Crow", "The Tortoise and the Hare"]);
    expect(aesop.more).toBe(false);
    expect(await dataOf(server.searchBooks({ text: "a book that nobody wrote", page: 1 }))).toEqual({
      candidates: [],
      more: false,
    });
  });

  test("a search gives five candidates to a page, says whether a next page exists and ends at the last", async () => {
    const { server } = await signedInWithBook();

    const one = await dataOf(server.searchBooks({ text: "tale", page: 1 }));
    const two = await dataOf(server.searchBooks({ text: "tale", page: 2 }));
    const three = await dataOf(server.searchBooks({ text: "tale", page: 3 }));
    const beyond = await dataOf(server.searchBooks({ text: "tale", page: 4 }));

    expect([one, two, three, beyond].map(({ candidates, more }) => [candidates.length, more])).toEqual([
      [5, true],
      [5, true],
      [2, false],
      [0, false],
    ]);
    expect(one.candidates[0]?.title).not.toBe(two.candidates[0]?.title);
  });

  test("a language limits the search to books in that language, and an author to books of that author", async () => {
    const { server } = await signedInWithBook();

    const dutch = await dataOf(server.searchBooks({ text: "tale", language: knownLanguage("nl"), page: 1 }));
    const bram = await dataOf(server.searchBooks({ text: "tale", author: " bram TALE ", page: 1 }));
    const both = await dataOf(server.searchBooks({ text: "tale", language: knownLanguage("en"), author: "Bram Tale", page: 1 }));

    expect(dutch.candidates.map(({ language }) => language)).toEqual(Array(5).fill(knownLanguage("nl")));
    expect(dutch.more).toBe(false);
    expect(bram.candidates.every(({ authors }) => authors.includes("Bram Tale"))).toBe(true);
    expect(bram.candidates).toHaveLength(4);
    expect(both.candidates).toHaveLength(3);
    expect(await dataOf(server.searchBooks({ text: "fox", language: knownLanguage("de"), page: 1 }))).toEqual({
      candidates: [],
      more: false,
    });
  });

  test("a search is refused for a page or an author or a language outside the bounds, in the order of the core server", async () => {
    const { server } = await signedInWithBook();
    const tooLong = "a".repeat(AUTHOR_MAX_LENGTH + 1);

    for (const page of [0, 11, -1]) {
      expect(await server.searchBooks({ text: "fox", page })).toEqual(rejected("book_search_page_out_of_range"));
    }
    expect(await server.searchBooks({ text: "fox", page: 10 })).toEqual({
      kind: "confirmed",
      data: { candidates: [], more: false },
    });
    expect(await server.searchBooks({ text: "fox", author: tooLong, page: 1 })).toEqual(
      rejected("book_search_author_too_long"),
    );
    expect(await server.searchBooks({ text: "fox", author: `  ${"a".repeat(AUTHOR_MAX_LENGTH)} `, page: 1 })).toEqual({
      kind: "confirmed",
      data: { candidates: [], more: false },
    });
    expect(await server.searchBooks({ text: "fox", language: unchecked("dut"), page: 1 })).toEqual(
      rejected("language_malformed"),
    );
    // The text is checked before the page, the page before the author, the author before the language.
    expect(await server.searchBooks({ text: " ", author: tooLong, page: 0 })).toEqual(rejected("book_search_blank"));
    expect(await server.searchBooks({ text: "fox", author: tooLong, page: 0 })).toEqual(
      rejected("book_search_page_out_of_range"),
    );
    expect(await server.searchBooks({ text: "fox", author: tooLong, language: unchecked("dut"), page: 1 })).toEqual(
      rejected("book_search_author_too_long"),
    );
  });

  test("a search is refused when it is blank or too long, and after trimming the maximum is accepted", async () => {
    const { server } = await signedInWithBook();

    expect(await server.searchBooks({ text: " \n ", page: 1 })).toEqual(rejected("book_search_blank"));
    expect(await server.searchBooks({ text: `  ${"a".repeat(SEARCH_MAX_LENGTH)} `, page: 1 })).toEqual({
      kind: "confirmed",
      data: { candidates: [], more: false },
    });
    expect(await server.searchBooks({ text: "a".repeat(SEARCH_MAX_LENGTH + 1), page: 1 })).toEqual(
      rejected("book_search_too_long"),
    );
  });

  test("a search for the outage word is told that the catalogue is unavailable", async () => {
    const { server } = await signedInWithBook();

    expect(await server.searchBooks({ text: ` ${OUTAGE_SEARCH} `, page: 1 })).toEqual(rejected("book_catalogue_unavailable"));
  });

  test("a search without a sign-in is answered 'not signed in'", async () => {
    const { server } = await signedInWithBook();
    await server.signOut();

    expect(await server.searchBooks({ text: "fox", page: 1 })).toEqual(notSignedIn);
  });

  test("a photo of a book is read: the title, the author and the language of the invented book of the catalogue", async () => {
    const { server } = await signedInWithBook();

    const recognition = await dataOf(server.recognisePhoto(photoOf(1000)));

    expect(recognition).toEqual({ title: "A Tale of 2 Owls", author: "Anna Tale", language: knownLanguage("en") });
    const found = await dataOf(server.searchBooks({ text: recognition.title ?? "", page: 1 }));
    expect(found.candidates.map(({ title }) => title)).toEqual(["A Tale of 2 Owls"]);
  });

  test("a photo of a PNG or a WebP is read, and the maximum size is accepted", async () => {
    const { server } = await signedInWithBook();
    const png = [0x89, 0x50, 0x4e, 0x47, 0x0d, 0x0a, 0x1a, 0x0a];
    const webp = [0x52, 0x49, 0x46, 0x46, 0, 0, 0, 0, 0x57, 0x45, 0x42, 0x50];

    expect(await server.recognisePhoto(photoOf(100, png, "image/png"))).toMatchObject(confirmed);
    expect(await server.recognisePhoto(photoOf(100, webp, "image/webp"))).toMatchObject(confirmed);
    expect(await server.recognisePhoto(photoOf(PHOTO_MAX_BYTES))).toMatchObject(confirmed);
  });

  test("a photo is refused when it is too large, or when it is no JPEG, PNG or WebP, and the size is checked first", async () => {
    const { server } = await signedInWithBook();

    expect(await server.recognisePhoto(photoOf(PHOTO_MAX_BYTES + 1))).toEqual(rejected("book_photo_too_large"));
    expect(await server.recognisePhoto(photoOf(100, GIF_START))).toEqual(rejected("book_photo_malformed"));
    expect(await server.recognisePhoto(photoOf(0, []))).toEqual(rejected("book_photo_malformed"));
    expect(await server.recognisePhoto(photoOf(PHOTO_MAX_BYTES + 1, GIF_START))).toEqual(rejected("book_photo_too_large"));
  });

  test("a photo without a sign-in is answered 'not signed in', and a body beyond the bound is refused before that", async () => {
    const { server } = await signedInWithBook();
    await server.signOut();

    expect(await server.recognisePhoto(photoOf(1000))).toEqual(notSignedIn);
    expect(await server.recognisePhoto(photoOf(1000, GIF_START))).toEqual(notSignedIn);
    expect(await server.recognisePhoto(photoOf(PHOTO_MAX_BYTES + 1))).toEqual(notSignedIn);
    expect(await server.recognisePhoto(photoOf(PHOTO_MAX_BYTES * 2))).toEqual(rejected("book_photo_too_large"));
  });

  test("a text is split at 'by' or 'door' into the title and the author", async () => {
    const { server } = await signedInWithBook();

    expect(await dataOf(server.recogniseText("A Tale of 2 Owls by Anna Tale"))).toEqual({
      title: "A Tale of 2 Owls",
      author: "Anna Tale",
    });
    expect(await dataOf(server.recogniseText("  De uil  door  Anna Tale "))).toEqual({
      title: "De uil",
      author: "Anna Tale",
    });
    expect(await dataOf(server.recogniseText("  fox  "))).toEqual({ title: "fox" });
    expect(await dataOf(server.recogniseText("fox by "))).toEqual({ title: "fox" });
  });

  test("a text without a title is not recognised", async () => {
    const { server } = await signedInWithBook();

    expect(await server.recogniseText("by Anna Tale")).toEqual(rejected("book_not_recognised"));
  });

  test("a text is refused when it is blank or too long, then recognised, and the outage word is told", async () => {
    const { server } = await signedInWithBook();

    expect(await server.recogniseText(" \n ")).toEqual(rejected("book_search_blank"));
    expect(await server.recogniseText("a".repeat(SEARCH_MAX_LENGTH + 1))).toEqual(rejected("book_search_too_long"));
    expect(await server.recogniseText(` ${OUTAGE_RECOGNITION} `)).toEqual(rejected("book_recognition_unavailable"));
    await server.signOut();
    expect(await server.recogniseText(" ")).toEqual(notSignedIn);
  });

  test("a rejected book is not added", async () => {
    const { server } = await signedInWithBook();

    await server.addBook({ title: "x", language: unchecked("e") });

    expect(await dataOf(server.listBooks())).toHaveLength(1);
  });

  test("a start of a taken identifier with an unknown book names the book", async () => {
    const { server } = await reading();

    expect(await server.startReadingSession(first, { bookId: unknownBook, startedAt })).toEqual(
      rejected("book_unknown"),
    );
  });

  test("a write of a reading session that was never started is rejected as unknown", async () => {
    const { server } = await signedInWithBook();

    expect(await server.stopReading(first, { stoppedAt })).toEqual(rejected("reading_session_unknown"));
    expect(await server.submitSummary(first, summary)).toEqual(rejected("reading_session_unknown"));
    expect(await server.getReadingSession(first)).toEqual(rejected("reading_session_unknown"));
  });

  test("a start again with the same content is answered with the recorded state, and another start is a conflict", async () => {
    const { server, bookId } = await reading();
    await dataOf(server.stopReading(first, { stoppedAt }));

    expect(await server.startReadingSession(first, { bookId, startedAt: "2026-03-14T16:00:00Z" })).toMatchObject(
      confirmed,
    );
    expect(await dataOf(server.getReadingSession(first))).toMatchObject({ state: "awaiting_summary" });
    expect(await server.startReadingSession(first, { bookId, startedAt: later })).toEqual(
      rejected("reading_session_conflict"),
    );
  });

  test("a stop before the start is rejected", async () => {
    const { server } = await reading();

    expect(await server.stopReading(first, { stoppedAt: "2026-03-14T15:59:59.000Z" })).toEqual(
      rejected("reading_session_stopped_before_start"),
    );
    expect(await dataOf(server.getReadingSession(first))).toMatchObject({ state: "reading" });
  });

  test("a stop again at the same moment is answered with the recorded state, and a stop at another moment is rejected", async () => {
    const server = await awaitingSummary();

    expect(await server.stopReading(first, { stoppedAt: "2026-03-14T16:20:00Z" })).toMatchObject(confirmed);
    expect(await server.stopReading(first, { stoppedAt: later })).toEqual(rejected("reading_session_not_reading"));
    expect(await dataOf(server.getReadingSession(first))).toMatchObject({ state: "awaiting_summary", stoppedAt });
  });

  test("a stop repeated after the summary is rejected, at the same moment too", async () => {
    const server = await awaitingSummary();
    await dataOf(server.submitSummary(first, summary));

    expect(await server.stopReading(first, { stoppedAt })).toEqual(rejected("reading_session_not_reading"));
    expect(await server.stopReading(first, { stoppedAt: later })).toEqual(rejected("reading_session_not_reading"));
    expect(await dataOf(server.getReadingSession(first))).toMatchObject({ state: "completed" });
  });

  test("a summary of a reading session that is not stopped is rejected", async () => {
    const { server } = await reading();

    expect(await server.submitSummary(first, summary)).toEqual(rejected("reading_session_not_awaiting_summary"));
    expect(await dataOf(server.getReadingSession(first))).toMatchObject({ state: "reading" });
  });

  test("a blank summary and a summary written before the stop are rejected", async () => {
    const server = await awaitingSummary();

    expect(await server.submitSummary(first, { text: " \n ", writtenAt })).toEqual(rejected("summary_blank"));
    expect(await server.submitSummary(first, { ...summary, writtenAt: "2026-03-14T16:19:59.000Z" })).toEqual(
      rejected("summary_written_before_stop"),
    );
    expect(await dataOf(server.getReadingSession(first))).toMatchObject({ state: "awaiting_summary" });
  });

  test("a summary of the maximum length is accepted, a longer one is rejected before the moment is checked", async () => {
    const server = await awaitingSummary();
    const longer = { text: ` ${"a".repeat(SUMMARY_MAX_LENGTH + 1)} `, writtenAt: "2026-03-14T16:19:59.000Z" };

    expect(await server.submitSummary(first, longer)).toEqual(rejected("summary_too_long"));
    expect(await server.submitSummary(first, { text: " ", writtenAt: later })).toEqual(rejected("summary_blank"));
    expect(await server.submitSummary(first, { text: `\n${"a".repeat(SUMMARY_MAX_LENGTH)} `, writtenAt })).toMatchObject(
      confirmed,
    );
  });

  test("a summary again with the same content is answered with the recorded state, and another summary is rejected", async () => {
    const server = await awaitingSummary();
    await dataOf(server.submitSummary(first, summary));

    expect(await server.submitSummary(first, summary)).toMatchObject(confirmed);
    expect(await server.submitSummary(first, { text: "A crow outwits a fox.", writtenAt })).toEqual(
      rejected("reading_session_not_awaiting_summary"),
    );
    expect(await server.submitSummary(first, { ...summary, writtenAt: later })).toEqual(
      rejected("reading_session_not_awaiting_summary"),
    );
    expect(await dataOf(server.getReadingSession(first))).toMatchObject({ state: "completed" });
  });
});

describe.each(standIns)("the goals and the theme, as $name answers them", ({ open }) => {
  /** A household in which this account is signed in. */
  async function signedIn(name: string = bookworm.name): Promise<Api> {
    const server = open();
    await dataOf(server.signIn({ name, password: PASSWORD }));
    return server;
  }

  test("ACC-009 the goals are stored, each once and in the order of the skills, and an empty choice is refused", async () => {
    const server = await signedIn();
    expect((await dataOf(server.getAccount())).goals).toEqual([]);

    const set = await dataOf(server.setGoals(["reading_speed", "vocabulary", "reading_speed"]));

    expect(set.goals).toEqual(["vocabulary", "reading_speed"]);
    expect(await server.setGoals([])).toEqual(rejected("goals_empty"));
    expect((await dataOf(server.getAccount())).goals).toEqual(["vocabulary", "reading_speed"]);
    await dataOf(server.signOut() as Promise<Answer<unknown>>);
    expect((await dataOf(server.signIn({ name: bookworm.name, password: PASSWORD }))).goals).toEqual(set.goals);
  });

  // The fake core server knows storyteller as a parent.
  test("ACC-010 an account sets its own goals and theme, a parent too, and no other account changes", async () => {
    const server = await signedIn(storyteller.name);

    await dataOf(server.setGoals(["comprehension"]));
    await dataOf(server.setTheme("light"));

    expect(await dataOf(server.getAccount())).toMatchObject({ goals: ["comprehension"], theme: "light" });
    await dataOf(server.signIn({ name: bookworm.name, password: PASSWORD }));
    const reader = await dataOf(server.getAccount());
    expect(reader.goals).toEqual([]);
    expect(reader).not.toHaveProperty("theme");
  });

  test("ACC-011 a theme is set, replaced and cleared", async () => {
    const server = await signedIn();

    expect(await dataOf(server.setTheme("dark"))).toMatchObject({ theme: "dark" });
    expect(await dataOf(server.setTheme("light"))).toMatchObject({ theme: "light" });
    expect(await dataOf(server.setTheme(null))).not.toHaveProperty("theme");
  });

  test("ACC-009 a change needs a sign-in", async () => {
    const server = open();

    expect(await server.setGoals(["vocabulary"])).toEqual(notSignedIn);
    expect(await server.setTheme("dark")).toEqual(notSignedIn);
    expect(await server.listThemes()).toEqual(notSignedIn);
    expect(await server.buyTheme("meadow", 700)).toEqual(notSignedIn);
  });

  /** Read twenty minutes on each of so many days: 40 dog-ears a day for the time, and five from the second day. */
  async function readDays(server: Api, days: number): Promise<void> {
    const book = await dataOf(server.addBook({ title: "The Fox and the Crow", language: knownLanguage("en") }));
    for (let day = 0; day < days; day += 1) {
      const date = new Date(Date.UTC(2026, 0, 1 + day, 16));
      const id = `00000000-0000-4000-8000-0000000001${String(day).padStart(2, "0")}`;
      const stopped = new Date(date.getTime() + 20 * 60_000).toISOString();
      await dataOf(server.startReadingSession(id, { bookId: book.id, startedAt: date.toISOString() }) as Promise<Answer<unknown>>);
      await dataOf(server.stopReading(id, { stoppedAt: stopped }) as Promise<Answer<unknown>>);
      await dataOf(server.completeWithoutSummary(id, { completedAt: stopped }) as Promise<Answer<unknown>>);
      await dataOf(server.requestAssessment(id, { language: "en" }) as Promise<Answer<unknown>>);
    }
  }

  test("THEME-005 a new account has a balance of zero and owns none of the six further themes", async () => {
    const server = await signedIn();

    const { points, themes } = await dataOf(server.listThemes());

    expect(points).toBe(0);
    expect(themes).toEqual([
      { theme: "meadow", owned: false, price: 700 },
      { theme: "deep_sea", owned: false, price: 1400 },
      { theme: "strawberry", owned: false, price: 2100 },
      { theme: "campfire", owned: false, condition: { kind: "streak_days", target: 30, reached: 0 } },
      { theme: "treasure_map", owned: false, condition: { kind: "finished_books", target: 5, reached: 0 } },
      { theme: "northern_lights", owned: false, condition: { kind: "met_challenges", target: 5, reached: 0 } },
    ]);
  });

  test("THEME-006 THEME-007 a purchase is refused until the balance covers it, and happens once", async () => {
    const server = await signedIn();

    expect(await server.buyTheme("meadow", 700)).toEqual(rejected("balance_too_low"));
    expect(await server.buyTheme("meadow", 600)).toEqual(rejected("theme_not_for_sale"));
    expect(await server.buyTheme("campfire", 700)).toEqual(rejected("theme_not_for_sale"));
    expect(await server.buyTheme("dark", 700)).toEqual(rejected("theme_owned"));
    expect(await server.setTheme("meadow")).toEqual(rejected("theme_not_owned"));

    await readDays(server, 16);
    const { points } = await dataOf(server.listThemes());
    const bought = await dataOf(server.buyTheme("meadow", 700));

    expect(bought.points).toBe(points - 700);
    expect(bought.themes[0]).toEqual({ theme: "meadow", owned: true, price: 700 });
    expect((await dataOf(server.getBalance())).points).toBe(points - 700);
    expect(await server.buyTheme("meadow", 700)).toEqual(rejected("theme_owned"));
    expect(await dataOf(server.setTheme("meadow"))).toMatchObject({ theme: "meadow" });
  });

  test("THEME-003 a streak of 30 days earns its theme", async () => {
    const server = await signedIn();

    await readDays(server, 30);

    const { themes } = await dataOf(server.listThemes());
    expect(themes[3]).toEqual({
      theme: "campfire",
      owned: true,
      condition: { kind: "streak_days", target: 30, reached: 30 },
    });
  });

  test("SES-014 a reading session records the goals of its first start, and none where the start gives none", async () => {
    const server = await signedIn();
    const book = await dataOf(server.addBook({ title: "The Fox and the Crow", language: knownLanguage("en") }));
    const start = { bookId: book.id, startedAt };

    await dataOf(server.startReadingSession(first, { ...start, goals: ["vocabulary"] }));
    await dataOf(server.setGoals(["reading_speed"]));
    expect(await server.startReadingSession(first, { ...start, goals: ["reading_speed"] })).toMatchObject(confirmed);
    await dataOf(server.startReadingSession(second, start));

    expect((await dataOf(server.getReadingSession(first))).goals).toEqual(["vocabulary"]);
    expect(await dataOf(server.getReadingSession(second))).not.toHaveProperty("goals");
    const unfinished = await dataOf(server.listUnfinishedReadingSessions());
    expect(unfinished.map((session) => session.goals)).toEqual([["vocabulary"], undefined]);
  });
});

test("WORD-008 the collection shows the newest explanation of a sentence, else the newest general one", () => {
  /** A handed-in reading session of this book that names "beak", explained with this sentence or in general. */
  const named = (bookId: string, explanation: string, quote: string): WithWords => ({
    readingSession: { id: bookId, bookId, startedAt, state: "completed" },
    language: "en",
    day: "2026-03-14",
    named: [{ text: "beak", way: "typed" }],
    questions: [
      { id: bookId, text: "?", options: ["a", "b", "c"], rightOption: 0, quote, askedAgain: false, word: "beak", explanation },
    ],
  });
  const shown = (...sessions: WithWords[]) => collectionOf(sessions, 1).words[0];

  const sentence = shown(named("one", "A bill.", "It has a beak."), named("two", "A mouth.", ""));
  expect(sentence).toMatchObject({ bookId: "one", explanation: "A bill.", quote: "It has a beak." });
  const later = shown(named("one", "A bill.", ""), named("two", "A mouth.", "A sharp beak."));
  expect(later).toMatchObject({ bookId: "two", explanation: "A mouth.", quote: "A sharp beak." });
  const general = shown(named("one", "A bill.", ""), named("two", "A mouth.", ""));
  expect(general).toMatchObject({ bookId: "two", explanation: "A mouth." });
  expect(general).not.toHaveProperty("quote");
});

test("ACC-009 a change of the tier keeps the goals and the theme", async () => {
  const server = fakeCoreServer([bookworm, storyteller]);
  await dataOf(server.signIn({ name: bookworm.name, password: PASSWORD }));
  await dataOf(server.setGoals(["vocabulary"]));
  await dataOf(server.setTheme("dark"));
  await dataOf(server.signIn({ name: storyteller.name, password: PASSWORD }));

  const changed = await dataOf(server.setTier(bookworm.id, { givenTier: "navigator" }));

  expect(changed).toMatchObject({ goals: ["vocabulary"], theme: "dark" });
});

test.each([
  ["above", "2020-01-01", "navigator"],
  ["below", "2000-01-01", "starter"],
  ["without a birth date", undefined, "explorer"],
] as const)("TIER-001 a given tier %s of the age stands in its place", async (_, birthDate, givenTier) => {
  const server = fakeCoreServer([bookworm, storyteller]);
  await dataOf(server.signIn({ name: storyteller.name, password: PASSWORD }));

  const settings = birthDate === undefined ? { givenTier } : { birthDate, givenTier };
  expect(await dataOf(server.setTier(bookworm.id, settings))).toMatchObject({ tier: givenTier, givenTier });
  const byAge = await dataOf(server.setTier(bookworm.id, birthDate === undefined ? {} : { birthDate }));
  expect(byAge).not.toHaveProperty("givenTier");
});

describe("SES-022 a summary after a hand-in without one", () => {
  const completedAt = writtenAt;

  /** A reading session with a page that was handed in without a summary. */
  async function handedIn(server: Api): Promise<void> {
    await dataOf(server.signIn({ name: bookworm.name, password: PASSWORD }));
    const goals: Skill[] = ["comprehension"];
    const book = await dataOf(server.addBook({ title: "The Fox and the Crow", language: knownLanguage("en") }));
    await dataOf(server.startReadingSession(first, { bookId: book.id, startedAt, goals }));
    await dataOf(server.stopReading(first, { stoppedAt }));
    await dataOf(server.scanPages(first, second, photoOf(100), stoppedAt));
    await dataOf(server.completeWithoutSummary(first, { completedAt }));
  }

  test.each(standIns)("$name takes it in place of the hand-in, whose repeat it then refuses", async ({ open }) => {
    const server = open();
    await handedIn(server);
    expect(await server.completeWithoutSummary(first, { completedAt })).toMatchObject(confirmed);

    expect(await server.submitSummary(first, summary)).toMatchObject(confirmed);

    expect(await dataOf(server.getReadingSession(first))).toMatchObject({ summary: { text: summary.text } });
    expect(await server.submitSummary(first, summary)).toMatchObject(confirmed);
    expect(await server.submitSummary(first, { ...summary, text: "Another." })).toEqual(
      rejected("reading_session_not_awaiting_summary"),
    );
    expect(await server.completeWithoutSummary(first, { completedAt })).toEqual(
      rejected("reading_session_not_awaiting_summary"),
    );
  });

  test.each(standIns)("$name refuses a blank one, one too long and one from before the stop", async ({ open }) => {
    const server = open();
    await handedIn(server);

    expect(await server.submitSummary(first, { text: " ", writtenAt })).toEqual(rejected("summary_blank"));
    const long = "a".repeat(SUMMARY_MAX_LENGTH + 1);
    expect(await server.submitSummary(first, { text: long, writtenAt })).toEqual(rejected("summary_too_long"));
    expect(await server.submitSummary(first, { ...summary, writtenAt: startedAt })).toEqual(
      rejected("summary_written_before_stop"),
    );
  });

  test.each(standIns)("$name refuses it once a question has an answer", async ({ open }) => {
    const server = open();
    await handedIn(server);
    await dataOf(server.requestAssessment(first, { language: knownLanguage("en") }));
    // The mock household finds the questions at the request after the first.
    await dataOf(server.getReadingSession(first));
    const { questions } = await dataOf(server.getReadingSession(first));
    await dataOf(server.answerQuestion(first, questions?.[0]?.id ?? "", { option: 0 }));

    expect(await server.submitSummary(first, summary)).toEqual(rejected("reading_session_not_awaiting_summary"));
    expect(await dataOf(server.getReadingSession(first))).not.toHaveProperty("summary");
  });

  test("SES-022 a summary that came after its questions has no findings", async () => {
    const server = fakeCoreServer([bookworm]);
    await handedIn(server);
    await dataOf(server.requestAssessment(first, { language: knownLanguage("en") }));
    const before = await dataOf(server.getReadingSession(first));

    await dataOf(server.submitSummary(first, summary));
    for (const question of [...(before.questions ?? []), ...(before.inferentialQuestions ?? [])]) {
      await dataOf(server.answerQuestion(first, question.id, { option: 0 }));
    }

    const after = await dataOf(server.getReadingSession(first));
    expect(after.questions?.map(({ id }) => id)).toEqual(before.questions?.map(({ id }) => id));
    expect(after).not.toHaveProperty("summaryFindings");
  });
});

describe("the book languages and the household, as the core server answers them", () => {
  const nl = "nl";

  test.each(standIns)("$name stores an app language, tells it to the account and clears it", async ({ open }) => {
    const server = open();
    const own = await dataOf(server.signIn({ name: "storyteller", password: PASSWORD }));

    const set = await dataOf(server.setAppLanguage(own.id, knownLanguage(nl)));
    const asked = await dataOf(server.getAccount());
    const cleared = await dataOf(server.setAppLanguage(own.id, null));

    expect([set.appLanguage, asked.appLanguage]).toEqual([nl, nl]);
    expect(cleared).not.toHaveProperty("appLanguage");
  });

  test("an app language is refused as the core server refuses it", async () => {
    const server = fakeCoreServer([bookworm, storyteller]);
    await dataOf(server.signIn({ name: bookworm.name, password: PASSWORD }));

    expect(await server.setAppLanguage(storyteller.id, knownLanguage(nl))).toEqual(rejected("not_a_parent"));
    expect(await server.setAppLanguage(bookworm.id, unchecked("xx"))).toEqual(rejected("language_malformed"));
    await dataOf(server.signIn({ name: storyteller.name, password: PASSWORD }));
    expect(await server.setAppLanguage(unknownBook, knownLanguage(nl))).toEqual(rejected("account_not_found"));
  });

  test("every code is parsed before the repeats are looked for", async () => {
    const server = fakeCoreServer([bookworm, storyteller]);
    await dataOf(server.signIn({ name: storyteller.name, password: PASSWORD }));
    const codes = [knownLanguage(nl), knownLanguage(nl), unchecked("xx")];

    expect(await server.setBookLanguages(storyteller.id, codes)).toEqual(rejected("language_malformed"));
    expect(await server.setBookLanguages(storyteller.id, codes.slice(0, 2))).toEqual(
      rejected("book_languages_repeated"),
    );
  });

  test("the household is ordered by the lower-cased name in code-point order, then by identifier", async () => {
    const names = ["Mia-Anne", "Émile", "Mia Rose", "mia rose"];
    const accounts = names.map((name, place) => ({
      id: `00000000-0000-4000-8000-00000000010${String(place)}`,
      name,
      role: "reader" as const,
      bookLanguages: [],
      tier: "navigator" as const,
      goals: [],
    }));
    const server = fakeCoreServer([storyteller, ...accounts]);
    await dataOf(server.signIn({ name: storyteller.name, password: PASSWORD }));

    const listed = await dataOf(server.listAccounts());

    expect(listed.map((account) => account.name)).toEqual(["Mia Rose", "mia rose", "Mia-Anne", "storyteller", "Émile"]);
  });
});

describe.each(standIns)("the statistics over time, as $name answers them", ({ open }) => {
  test("STAT-004 a handed-in reading session has its day, its book, its start and its reading time", async () => {
    const server = open();
    expect(await server.getStatistics()).toEqual(notSignedIn);
    await dataOf(server.signIn({ name: bookworm.name, password: PASSWORD }));
    const book = await dataOf(server.addBook({ title: "The Fox and the Crow", language: knownLanguage("en") }));
    expect(await dataOf(server.getStatistics())).toEqual([]);
    await dataOf(server.startReadingSession(first, { bookId: book.id, startedAt }));
    await dataOf(server.stopReading(first, { stoppedAt }));
    expect(await dataOf(server.getStatistics())).toEqual([]);
    await dataOf(server.completeWithoutSummary(first, { completedAt: stoppedAt }));

    expect(await dataOf(server.getStatistics())).toEqual([
      {
        bookId: book.id,
        day: "2026-03-14",
        language: knownLanguage("en"),
        startsBook: true,
        statistics: [{ key: "reading_minutes", value: 20 }],
      },
    ]);
  });
});

test("SCAN-012 SCAN-047 a page that prints no number is told with the one that follows from the page beside it", () => {
  let household: Household = { ...EMPTY_HOUSEHOLD, accounts: [bookworm] };
  const server = createCoreServer(
    {
      read: () => household,
      write: (next) => {
        household = next;
      },
    },
    {
      accountOf: () => bookworm,
      isCutOff: () => false,
      pagesOfScan: () => [{ number: 12, words: 10 }, { words: 10 }],
    },
  );
  server.holdSignIn(bookworm);
  const added = server.addBook(bookworm, { title: "The Fox and the Crow", language: "en" });
  const bookId = added.kind === "confirmed" ? added.data.id : "";
  server.startReadingSession(bookworm, first, { bookId, startedAt });
  server.stopReading(bookworm, first, { stoppedAt });

  server.scanPages(bookworm, first, second, { photo: "/9j/4A==", mediaType: "image/jpeg", takenAt: writtenAt });

  expect(server.getReadingSession(bookworm, first)).toMatchObject({
    data: {
      photoPages: [
        {
          scanId: second,
          pages: [
            { given: true, number: 12 },
            { given: true, number: 13 },
          ],
        },
      ],
    },
  });
});

describe("the statistics over time of a reading session with pages of many words", () => {
  /** A stand-in on which each photo shows a page of 1000 words, on which bookworm is signed in with one book. */
  function made() {
    let household: Household = { ...EMPTY_HOUSEHOLD, accounts: [bookworm] };
    let page = 0;
    const server = createCoreServer(
      {
        read: () => household,
        write: (next) => {
          household = next;
        },
      },
      {
        accountOf: () => bookworm,
        isCutOff: () => false,
        pagesOfScan: () => {
          page += 1;
          return [{ number: page, words: 1000 }];
        },
      },
    );
    server.holdSignIn(bookworm);
    const added = server.addBook(bookworm, { title: "The Fox and the Crow", language: "en" });
    const bookId = added.kind === "confirmed" ? added.data.id : "";
    /** Read on a day of March from 16:00, photograph a page unless not, hand in and answer. */
    function read(id: string, day: number, minutes: number, { photo = true, wrong = 0, skipped = 0 } = {}): void {
      const from = `2026-03-${String(day)}T16:00:00.000Z`;
      const to = new Date(Date.parse(from) + minutes * 60_000).toISOString();
      server.startReadingSession(bookworm, id, { bookId, startedAt: from, goals: ["comprehension"] });
      server.stopReading(bookworm, id, { stoppedAt: to });
      server.completeWithoutSummary(bookworm, id, { completedAt: to });
      if (!photo) {
        return;
      }
      server.scanPages(bookworm, id, id.replace(/^0000/, "1111"), { photo: "/9j/4A==", mediaType: "image/jpeg", takenAt: to });
      if (skipped > 0) {
        // A second photo, of the page after the skipped ones.
        page += skipped;
        server.scanPages(bookworm, id, id.replace(/^0000/, "2222"), { photo: "/9j/4A==", mediaType: "image/jpeg", takenAt: to });
      }
      server.requestAssessment(bookworm, id, { language: "en" });
      server.assess();
      const found = server.getReadingSession(bookworm, id);
      const { questions = [], inferentialQuestions = [] } = found.kind === "confirmed" ? found.data : {};
      [...questions, ...inferentialQuestions].forEach(({ id: questionId, rightOption }, nth) => {
        server.answerQuestion(bookworm, id, questionId, { option: nth < wrong ? (rightOption + 1) % 3 : rightOption });
      });
    }
    const statistics = () => {
      const answer = server.getStatistics(bookworm);
      return answer.kind === "confirmed" ? answer.data : [];
    };
    const values = () => statistics().map((each) => Object.fromEntries(each.statistics.map(({ key, value }) => [key, value])));
    return { server, bookId, read, statistics, values, lose: () => (household = withoutDays(household)) };
  }

  function withoutDays(household: Household): Household {
    return {
      ...household,
      readingSessions: household.readingSessions.map(({ accountId, readingSession, scans = {} }) => ({
        accountId,
        readingSession,
        scans,
      })),
    };
  }

  const third = "00000000-0000-4000-8000-000000000003";

  test("STAT-001 STAT-002 a reading session with photos and answers has a speed, an understanding and a share", () => {
    const { read, values } = made();
    read(first, 10, 10);
    read(second, 11, 10, { wrong: 2 });
    read(third, 12, 10, { photo: false });

    expect(values()).toEqual([
      { reading_minutes: 10, reading_speed: 100, understanding: 100, right_inferential_answers: 100 },
      { reading_minutes: 10, understanding: 33, right_inferential_answers: 100 },
      { reading_minutes: 10 },
    ]);
  });

  test("STAT-001 a missing page counts in the speed", () => {
    const { read, values } = made();
    read(first, 10, 10, { skipped: 1 });

    // Pages 1 and 3 of 1000 words each, and the words of page 2.
    expect(values().map(({ reading_speed }) => reading_speed)).toEqual([300]);
  });

  test("STAT-001 more than 600 words a minute and a timer that ran on give no speed", () => {
    const { read, values } = made();
    read(first, 10, 1);
    read(second, 11, 90);

    expect(values().map(({ reading_speed }) => reading_speed)).toEqual([undefined, undefined]);
  });

  test("STAT-003 a book that is read again after its finish starts once more", () => {
    const { server, bookId, read, statistics } = made();
    read(first, 10, 10);
    read(second, 11, 10);
    server.finishBook(bookworm, bookId, { finishedAt: "2026-03-11T17:00:00.000Z" });
    read(third, 12, 10);

    expect(statistics().map(({ startsBook }) => startsBook)).toEqual([true, false, true]);
  });

  test("STAT-005 a reading session without a day has the date of its start in UTC", () => {
    const { read, statistics, lose } = made();
    read(first, 10, 10);
    lose();

    expect(statistics().map(({ day }) => day)).toEqual(["2026-03-10"]);
  });
});

// The mock household knows a parent by another name, so household.test.ts holds this case for it.
test("BOOK-016 a parent lists only their own books, and neither reads nor finishes a book of a reader", async () => {
  const server = fakeCoreServer([bookworm, storyteller]);
  await dataOf(server.signIn({ name: bookworm.name, password: PASSWORD }));
  const { id: bookId } = await dataOf(server.addBook({ title: "The Fox and the Crow", language: knownLanguage("en") }));
  await dataOf(server.signIn({ name: storyteller.name, password: PASSWORD }));
  const own = await dataOf(server.addBook({ title: "The Owl", language: knownLanguage("en") }));

  const listed = await dataOf(server.listBooks());

  expect(listed.map(({ id }) => id)).toEqual([own.id]);
  expect(await server.startReadingSession(first, { bookId, startedAt })).toEqual(rejected("book_unknown"));
  expect(await server.finishBook(bookId, { finishedAt: stoppedAt })).toEqual(rejected("book_unknown"));
  expect(await server.getBookProgress(bookId)).toEqual(rejected("book_unknown"));
  expect(await server.deleteBook(bookId)).toEqual(rejected("book_unknown"));
  expect(await server.getReadingSession(first)).toEqual(rejected("reading_session_unknown"));
  expect(await server.listFinishedBooks()).toEqual({ kind: "confirmed", data: [] });
  expect(await server.startReadingSession(first, { bookId: unknownBook, startedAt })).toEqual(rejected("book_unknown"));
  expect(await server.startReadingSession(second, { bookId: own.id, startedAt })).toMatchObject(confirmed);
  expect(await server.finishBook(own.id, { finishedAt: later })).toMatchObject(confirmed);
});

/** A household of bookworm, owl and storyteller with one book, whose owners a test sets. */
function ownedBook() {
  let household: Household = { ...EMPTY_HOUSEHOLD, accounts: [bookworm, owl, storyteller] };
  const server = createCoreServer(
    {
      read: () => household,
      write: (next) => {
        household = next;
      },
    },
    { accountOf: () => null, isCutOff: () => false },
  );
  server.holdSignIn(storyteller);
  const added = server.addBook(storyteller, { title: "The Fox and the Crow", language: "en" });
  const bookId = added.kind === "confirmed" ? added.data.id : "";
  function belongsTo(...owners: readonly string[]): void {
    const others = (household.bookOwners ?? []).filter((entry) => entry.bookId !== bookId);
    household = { ...household, bookOwners: [...others, ...owners.map((accountId) => ({ bookId, accountId }))] };
  }
  return { server, bookId, belongsTo };
}

test("BOOK-016 a reading session in a book that is no longer one's own goes on, and only its start is answered again", () => {
  const { server, bookId, belongsTo } = ownedBook();
  server.startReadingSession(storyteller, first, { bookId, startedAt });
  server.startReadingSession(storyteller, second, { bookId, startedAt });
  belongsTo(bookworm.id);

  expect(server.startReadingSession(storyteller, first, { bookId, startedAt })).toMatchObject(confirmed);
  expect(server.startReadingSession(storyteller, first, { bookId, startedAt: later })).toEqual({
    kind: "refused",
    code: "book_unknown",
  });
  expect(server.stopReading(storyteller, first, { stoppedAt })).toMatchObject(confirmed);
  expect(server.recordTimer(storyteller, first, { intervals: [{ startedAt, stoppedAt }] })).toMatchObject(confirmed);
  expect(server.submitSummary(storyteller, first, summary)).toMatchObject(confirmed);
  expect(server.discardReadingSession(storyteller, second)).toMatchObject(confirmed);
  expect(server.getBookProgress(storyteller, bookId)).toEqual({ kind: "refused", code: "book_unknown" });
});

test("BOOK-016 a parent is given the cover of a book of a reader, and another reader is not", () => {
  const { server, belongsTo } = ownedBook();
  const added = server.addBook(storyteller, { title: "The Owl", language: "en", coverId: "8461797" });
  const bookId = added.kind === "confirmed" ? added.data.id : "";
  server.holdSignIn(storyteller);
  belongsTo(bookworm.id);
  const cover = (account: typeof storyteller | typeof owl) => {
    server.holdSignIn(account);
    return server.getBookCover(account, bookId);
  };

  expect(cover(storyteller)).toMatchObject(confirmed);
  expect(cover(owl)).toEqual({ kind: "refused", code: "book_cover_unknown" });
});

test("BOOK-005 a book keeps the cover of a book of the account, else it is added without", () => {
  const { server } = ownedBook();
  const withCover = server.addBook(storyteller, { title: "The Owl", language: "en", coverId: "8461797" });
  const coverOfBook = withCover.kind === "confirmed" ? withCover.data.id : "";
  server.holdSignIn(bookworm);
  const readers = server.addBook(bookworm, { title: "The Hare", language: "en", coverId: "8461797" });
  const ofReader = readers.kind === "confirmed" ? readers.data.id : "";
  const copy = (account: typeof storyteller | typeof owl, of: string) => {
    server.holdSignIn(account);
    return server.addBook(account, { title: "The Owl", language: "en", coverOfBook: of });
  };

  expect(copy(storyteller, coverOfBook)).toMatchObject({ data: { hasCover: true } });
  expect(copy(storyteller, unknownBook)).toMatchObject({ data: { hasCover: false } });
  expect(copy(storyteller, ofReader)).toMatchObject({ data: { hasCover: false } });
  expect(copy(owl, coverOfBook)).toMatchObject({ data: { hasCover: false } });
});

test("BOOK-017 a parent who deletes a shared book leaves the part of the reader, and the last one removes it", () => {
  const { server, bookId, belongsTo } = ownedBook();
  belongsTo(storyteller.id, bookworm.id);
  server.holdSignIn(bookworm);
  server.startReadingSession(bookworm, first, { bookId, startedAt });
  server.finishBook(bookworm, bookId, { finishedAt: later });
  server.holdSignIn(storyteller);
  server.startReadingSession(storyteller, second, { bookId, startedAt });

  expect(server.deleteBook(storyteller, bookId)).toMatchObject(confirmed);

  expect(server.getReadingSession(storyteller, second)).toEqual({ kind: "refused", code: "reading_session_unknown" });
  expect(server.listBooks(storyteller)).toMatchObject({ data: [] });
  server.holdSignIn(bookworm);
  expect(server.getReadingSession(bookworm, first)).toMatchObject(confirmed);
  expect(server.listBooks(bookworm)).toMatchObject({ data: [{ id: bookId }] });
  expect(server.deleteBook(bookworm, bookId)).toMatchObject(confirmed);
  expect(server.listBooks(bookworm)).toMatchObject({ data: [] });
});

test.each(["setBookLanguages", "setAppLanguage"] as const)(
  "ACC-006 %s changes a reader and the parent's own account, and no other parent",
  async (operation) => {
    const otherParent = { ...storyteller, id: "00000000-0000-4000-8000-00000000000f", name: "teller" };
    const server = fakeCoreServer([bookworm, owl, storyteller, otherParent]);
    const change = async (accountId: string) =>
      operation === "setBookLanguages"
        ? server.setBookLanguages(accountId, [knownLanguage("nl")])
        : server.setAppLanguage(accountId, knownLanguage("nl"));
    await dataOf(server.signIn({ name: storyteller.name, password: PASSWORD }));

    expect(await change(bookworm.id)).toMatchObject(confirmed);
    expect(await change(storyteller.id)).toMatchObject(confirmed);
    expect(await change(otherParent.id)).toEqual(rejected("account_not_a_reader"));
    expect(await change(unknownBook)).toEqual(rejected("account_not_found"));

    await dataOf(server.signIn({ name: bookworm.name, password: PASSWORD }));
    expect(await change(owl.id)).toEqual(rejected("not_a_parent"));
    expect(await change(unknownBook)).toEqual(rejected("not_a_parent"));
  },
);
