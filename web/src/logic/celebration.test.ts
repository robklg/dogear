import { describe, expect, test, vi } from "vitest";

import { knownLanguage } from "../mock/language";
import {
  fakeBookId,
  fakeClock,
  fakeCoreServer,
  fakeCoverPixels,
  fakeCovers,
  fakeCoverStore,
  fakeHistory,
  fakePhotoScaler,
  fakePhotoStore,
  fakeScheduler,
  fakeStorage,
  fakeUuidSource,
  pagePhoto,
  settled,
} from "../test/fakes";
import { celebrationOf, type CelebrationFrom } from "./celebration";
import { createLogic, type Account, type Book } from ".";
import type { ReadingSessionStatistics, Statistic } from "./ports";

const fox = fakeBookId(1);

const read: readonly Statistic[] = [
  { key: "reading_sessions", value: 2 },
  { key: "reading_minutes", value: 40 },
];
const nothingRead: readonly Statistic[] = [
  { key: "reading_sessions", value: 0 },
];
const kept: readonly Statistic[] = [{ key: "reading_sessions", value: 1 }];

/** Five reading sessions of the fox with a reading speed, the first of which starts it. */
const sessions: readonly ReadingSessionStatistics[] = Array.from(
  { length: 5 },
  (_, nth) => ({
    bookId: fox,
    day: "2026-03-10",
    language: knownLanguage("en"),
    startsBook: nth === 0,
    statistics: [{ key: "reading_speed", value: 100 }],
  }),
);

function from(over: Partial<CelebrationFrom> = {}): CelebrationFrom {
  return {
    bookId: fox,
    title: "The Fox and the Crow",
    cover: null,
    isNew: false,
    found: null,
    known: null,
    isWithoutEntry: false,
    isOffline: false,
    sessions: null,
    goals: [],
    locale: "en",
    ...over,
  };
}

const valuesOf = (over: Partial<CelebrationFrom>): string[] =>
  celebrationOf(from(over)).statistics.map(({ value }) => value);
const linesOf = (over: Partial<CelebrationFrom>): string[] =>
  celebrationOf(from(over)).lines.map(({ message }) => message);

test("SCREEN-088 the numbers are those of the told finished book, else those known before the finish", () => {
  expect(
    valuesOf({ found: { statistics: kept, told: true }, known: read }),
  ).toEqual(["1"]);
  expect(
    valuesOf({ found: { statistics: kept, told: false }, known: read }),
  ).toEqual(["2", "40 min"]);
  expect(
    celebrationOf(from({ found: { statistics: kept, told: false } }))
      .statistics,
  ).toEqual([]);
});

test("SCREEN-088 without whole numbers it says that they come, or without a connection that they come then", () => {
  const awaited = { found: { statistics: kept, told: false } };

  expect(celebrationOf(from(awaited)).notice).toBe("celebrationAwaited");
  expect(celebrationOf(from({ ...awaited, isOffline: true })).notice).toBe(
    "celebrationOffline",
  );
  expect(
    celebrationOf(from({ known: read, isOffline: true })).notice,
  ).toBeNull();
});

test.each([
  [
    "a told finished book without a reading session",
    { found: { statistics: [], told: true } },
  ],
  ["a book progress without a reading session", { known: nothingRead }],
  ["a finish that left no finished book", { isWithoutEntry: true }],
])(
  "SCREEN-088 SCREEN-089 %s shows no numbers, no notice and no goal",
  (_case, over) => {
    const shown = celebrationOf(
      from({ ...over, goals: ["vocabulary", "reading_speed"], sessions }),
    );

    expect([shown.statistics, shown.notice, shown.lines]).toEqual([
      [],
      null,
      [],
    ]);
  },
);

describe("SCREEN-089 how the goals went", () => {
  const told = { found: { statistics: read, told: true } };

  test("vocabulary alone without a learned word is told of without the statistics over time", () => {
    expect(linesOf({ ...told, goals: ["vocabulary"] })).toEqual([
      "celebrationWords",
    ]);
  });

  test("vocabulary alone with a learned word has nothing to tell", () => {
    const learned = {
      found: {
        statistics: [...read, { key: "words_learned", value: 1 }],
        told: true,
      },
    };

    expect(linesOf({ ...learned, goals: ["vocabulary"] })).toEqual([]);
  });

  test("vocabulary is not told of while the numbers are awaited", () => {
    expect(linesOf({ goals: ["vocabulary"], sessions })).toEqual([]);
  });

  test("each kind of goal waits for its own answer, and they stand in the order of the skills", () => {
    const goals = ["vocabulary", "reading_speed"];

    expect(linesOf({ ...told, goals })).toEqual(["celebrationWords"]);
    expect(linesOf({ goals, sessions })).toEqual(["bookSpeed"]);
    expect(linesOf({ ...told, goals, sessions })).toEqual([
      "celebrationWords",
      "bookSpeed",
    ]);
  });

  test("the sentence of too few reading sessions stands at the end", () => {
    const goals = ["vocabulary", "comprehension"];

    expect(linesOf({ ...told, goals, sessions })).toEqual([
      "celebrationWords",
      "celebrationTooFew",
    ]);
  });
});

const reader: Account = {
  id: "00000000-0000-4000-8000-00000000000a",
  name: "bookworm",
  role: "reader",
  bookLanguages: [],
  tier: "navigator",
  goals: ["reading_speed"],
};
const book: Book = {
  id: fox,
  title: "The Fox and the Crow",
  language: knownLanguage("en"),
  hasCover: false,
};

async function app(goals: Account["goals"] = ["reading_speed"], role: Account["role"] = "reader") {
  const account = { ...reader, goals, role };
  const server = fakeCoreServer([account], [book]);
  server.holdSignIn(account);
  server.completeSummaries();
  const statisticsAsked = vi.spyOn(server, "getStatistics");
  const clock = fakeClock();
  const history = fakeHistory("/");
  const logic = createLogic({
    api: server,
    covers: fakeCovers,
    coverPixels: fakeCoverPixels(),
    photos: fakePhotoScaler(),
    photoStore: fakePhotoStore(),
    coverStore: fakeCoverStore(),
    storage: fakeStorage(),
    history,
    clock,
    scheduler: fakeScheduler(),
    newId: fakeUuidSource(),
    bookLanguage: knownLanguage("en"),
    reload: () => undefined,
  });
  history.onMove(logic.navigation.follow);
  await logic.wake();
  await settled();
  return { logic, server, clock, history, statisticsAsked };
}

type App = Awaited<ReturnType<typeof app>>;

/** Read the book and hand in, on the screen of the submitted reading session. */
async function handIn({ logic, clock }: App): Promise<void> {
  logic.navigation.open("book");
  logic.bookmarks.start();
  clock.advance(20 * 60_000);
  logic.reading.stop();
  await settled();
  logic.scanning.add(pagePhoto());
  await settled();
  logic.reading.markScanned(true);
  logic.reading.changeDraft("A fox outwits a crow.");
  logic.reading.submit();
  await settled();
}

async function confirm({ logic, clock }: App): Promise<void> {
  clock.advance(60_000);
  logic.progress.ask(fox);
  logic.progress.confirm();
  await settled();
}

test("SCREEN-087 SCREEN-091 the finish opens the celebration, which moves until it is left", async () => {
  const made = await app();
  await handIn(made);
  made.logic.view.showBooks();
  await settled();
  made.logic.navigation.open("book");
  await settled();

  await confirm(made);

  expect(made.logic.view.screen.value).toBe("celebration");
  expect(made.logic.celebration.shown.value?.isNew).toBe(true);
  expect(made.logic.celebration.isOverSession.value).toBe(false);

  made.logic.navigation.back();
  await made.history.moved();
  expect(made.logic.view.screen.value).toBe("book");
  made.logic.celebration.open();
  await settled();
  expect(made.logic.celebration.shown.value?.isNew).toBe(false);
});

test("SCREEN-090 done leads back over a submitted reading session, and else to the books", async () => {
  const made = await app();
  await handIn(made);
  await confirm(made);
  expect(made.logic.view.screen.value).toBe("celebration");
  expect(made.logic.celebration.isOverSession.value).toBe(true);

  made.logic.celebration.done();
  await made.history.moved();
  expect(made.logic.view.screen.value).toBe("submitted");

  made.logic.view.showBooks();
  await made.history.moved();
  made.logic.navigation.open("book");
  made.logic.celebration.open();
  await settled();
  made.logic.celebration.done();
  await made.history.moved();
  expect(made.logic.view.screen.value).toBe("books");
});

test("SCREEN-090 the celebration of a book that is not finished leads to its book screen", async () => {
  const made = await app();
  made.logic.navigation.open("book");

  made.logic.navigation.open("celebration");

  expect(made.logic.view.screen.value).toBe("book");
  await made.history.moved();
  expect(made.logic.navigation.route.value).toBe("book");
});

test.each([
  [["reading_speed"], "reader", true],
  [["comprehension"], "reader", true],
  [["vocabulary"], "reader", false],
  // A reader without a goal gets the onboarding first. A parent does not.
  [[], "parent", false],
] as const)(
  "SCREEN-089 the statistics over time are asked for on the celebration with the goals %j of a %s: %s",
  async (goals, role, asked) => {
    const made = await app([...goals], role);
    made.logic.navigation.open("book");

    await confirm(made);

    expect(made.statisticsAsked.mock.calls.length > 0).toBe(asked);
  },
);
