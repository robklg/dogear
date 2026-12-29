// What both stand-ins of the core server tell a parent of a reader (ACC-012, STAT-013, STAT-014).
import { describe, expect, test } from "vitest";

import * as api from "../api";
import type { Answer, Api } from "../logic/ports";
import { fakeCoreServer, fakeStorage, PASSWORD } from "../test/fakes";
import { mockApi } from "../test/setup";
import { mockHouseholdHandlers } from "./household";
import { knownLanguage } from "./language";

const first = "00000000-0000-4000-8000-000000000001";
const second = "00000000-0000-4000-8000-000000000002";
const third = "00000000-0000-4000-8000-000000000003";
const unknown = "00000000-0000-4000-8000-0000000000ff";
const PAGE = { bytes: new Uint8Array([255, 216, 255]), mediaType: "image/jpeg" as const };
// The mock household takes the name "parent" for a parent, and every other one for a reader.
const account = { role: "reader", bookLanguages: [], tier: "navigator", goals: [] } as const;
const accounts = [
  { ...account, id: "00000000-0000-4000-8000-00000000000a", name: "bookworm" },
  { ...account, id: "00000000-0000-4000-8000-00000000000c", name: "parent", role: "parent" as const },
];

const standIns: readonly { readonly name: string; readonly open: () => Api }[] = [
  { name: "the fake core server", open: () => fakeCoreServer(accounts) },
  {
    name: "the mock household",
    open: () => {
      mockApi.use(...mockHouseholdHandlers(fakeStorage()));
      return api;
    },
  },
];

async function dataOf<Data>(answer: Promise<Answer<Data>>): Promise<Data> {
  const given = await answer;
  if (given.kind !== "confirmed") {
    throw new Error(JSON.stringify(given));
  }
  return given.data;
}

async function signIn(server: Api, name: string): Promise<string> {
  return (await dataOf(server.signIn({ name, password: PASSWORD }))).id;
}

async function add(server: Api, title: string): Promise<string> {
  const book = { title, author: "Aesop", language: knownLanguage("en"), pageCount: 48 };
  return (await dataOf(server.addBook(book))).id;
}

interface Session {
  readonly id: string;
  readonly bookId: string;
  readonly day: string;
  readonly scanned?: boolean;
  readonly stop?: boolean;
  readonly handIn?: boolean;
  /** Start with the goal vocabulary, so that the hand-in takes unknown words. */
  readonly words?: boolean;
}

async function read(server: Api, session: Session): Promise<void> {
  const { id, bookId, day, scanned, stop = true, handIn = stop, words } = session;
  const startedAt = `${day}T10:00:00.000Z`;
  const stoppedAt = `${day}T10:20:00.000Z`;
  const goals = words === true ? { goals: ["vocabulary" as const] } : {};
  await dataOf(server.startReadingSession(id, { bookId, startedAt, ...goals }));
  if (stop) {
    await dataOf(server.stopReading(id, { stoppedAt }));
  }
  if (scanned === true) {
    await dataOf(server.scanPages(id, id.replace("0000-4000", "0001-4000"), PAGE, stoppedAt));
  }
  if (handIn) {
    await dataOf(server.completeWithoutSummary(id, { completedAt: stoppedAt }));
  }
}

/** The household with both accounts known, the parent signed in last. */
async function household(open: () => Api) {
  const server = open();
  const readerId = await signIn(server, "bookworm");
  const parentId = await signIn(server, "parent");
  const asReader = async (): Promise<string> => signIn(server, "bookworm");
  const asParent = async (): Promise<string> => signIn(server, "parent");
  return { server, readerId, parentId, asReader, asParent };
}

describe.each(standIns)("what a parent is told of a reader, as $name answers it", ({ open }) => {
  test("ACC-012 only a parent is told, and only of a reader", async () => {
    const { server, readerId, parentId, asReader } = await household(open);
    const asks: readonly ((id: string) => Promise<unknown>)[] = [
      server.getReadingOfReader,
      server.getStatisticsOfReader,
      async (id) => server.listReadingSessionsOfReader(id, 1),
      server.listBooksOfReader,
      async (id) => server.getReadingSessionOfReader(id, first),
    ];

    for (const ask of asks) {
      expect(await ask(unknown)).toEqual({ kind: "rejected", code: "account_not_found" });
      expect(await ask(parentId)).toEqual({ kind: "rejected", code: "account_not_a_reader" });
    }
    await asReader();
    for (const ask of asks) {
      for (const id of [readerId, parentId, unknown]) {
        expect(await ask(id)).toEqual({ kind: "rejected", code: "not_a_parent" });
      }
    }
    await server.signOut();
    expect(await server.getReadingOfReader(readerId)).toEqual({ kind: "notSignedIn" });
  });

  test("SES-021 a parent gets a handed-in reading session as its reader does, with book, day and words", async () => {
    const { server, readerId, asReader, asParent } = await household(open);
    await asReader();
    const bookId = await add(server, "The Fox and the Crow");
    await read(server, { id: first, bookId, day: "2026-03-12", scanned: true, handIn: false, words: true });
    await dataOf(
      server.submitSummary(first, {
        text: "The crow dropped the cheese.",
        writtenAt: "2026-03-12T10:30:00.000Z",
        unknownWords: [{ text: "perched", way: "typed" }],
      }),
    );
    await dataOf(server.requestAssessment(first, { language: "en" }));
    await dataOf(server.getReadingSession(first));
    const own = await dataOf(server.getReadingSession(first));
    await read(server, { id: second, bookId, day: "2026-03-13" });
    await asParent();

    const told = await dataOf(server.getReadingSessionOfReader(readerId, first));
    const plain = await dataOf(server.getReadingSessionOfReader(readerId, second));

    const { book, day, unknownWords, ...rest } = told;
    expect(rest).toEqual(own);
    expect(day).toBe("2026-03-12");
    expect(book).toMatchObject({ id: bookId, title: "The Fox and the Crow" });
    expect(unknownWords).toMatchObject([{ text: "perched", language: "en", bookId, learned: false }]);
    expect(plain.summary).toBeUndefined();
    expect(plain.unknownWords).toBeUndefined();
  });

  test("SES-021 a parent gets a reading session whose questions are awaited as it stands", async () => {
    const { server, readerId, asReader, asParent } = await household(open);
    await asReader();
    const bookId = await add(server, "The Fox and the Crow");
    await read(server, { id: first, bookId, day: "2026-03-12", scanned: true });
    await asParent();

    const told = await dataOf(server.getReadingSessionOfReader(readerId, first));
    const again = await dataOf(server.getReadingSessionOfReader(readerId, first));

    expect(told.questionsAwaited).toBe(true);
    expect(told.questions).toBeUndefined();
    expect(again).toEqual(told);
  });

  test("SES-021 one that is not handed in, not of that reader or not there is unknown", async () => {
    const { server, readerId, asReader, asParent } = await household(open);
    const own = await add(server, "The Lion and the Mouse");
    await read(server, { id: third, bookId: own, day: "2026-03-14" });
    await asReader();
    const bookId = await add(server, "The Fox and the Crow");
    await read(server, { id: first, bookId, day: "2026-03-12", stop: false });
    await read(server, { id: second, bookId, day: "2026-03-13", handIn: false });
    await asParent();

    for (const id of [first, second, third, unknown]) {
      expect(await server.getReadingSessionOfReader(readerId, id)).toEqual({
        kind: "rejected",
        code: "reading_session_unknown",
      });
    }
  });

  test("STAT-013 STAT-014 a reader without a reading session has no day, no book and no statistics", async () => {
    const { server, readerId } = await household(open);

    expect(await dataOf(server.getReadingOfReader(readerId))).toEqual({ days: [] });
    expect(await dataOf(server.getStatisticsOfReader(readerId))).toEqual({ sessions: [], titles: new Map() });
  });

  test("STAT-013 the days, the streak and the book read last are those of the reader", async () => {
    const { server, readerId, asReader, asParent } = await household(open);
    const own = await add(server, "The Lion and the Mouse");
    await read(server, { id: third, bookId: own, day: "2026-03-14" });
    await asReader();
    const bookId = await add(server, "The Fox and the Crow");
    await read(server, { id: first, bookId, day: "2026-03-13", scanned: true });
    const days = await dataOf(server.listDaysRead());
    const { streak } = await dataOf(server.getBalance());
    const reading = await dataOf(server.getStatistics());
    await asParent();

    const told = await dataOf(server.getReadingOfReader(readerId));

    expect(told.days).toEqual(days);
    expect(told.streak).toEqual(streak);
    expect(told.bookReadLast).toMatchObject({ lastPage: 12, finished: false, book: { id: bookId, hasCover: false } });
    const statistics = await dataOf(server.getStatisticsOfReader(readerId));
    expect(statistics.sessions).toEqual(reading);
    expect([...statistics.titles]).toEqual([[bookId, "The Fox and the Crow"]]);
  });

  test("STAT-013 the newest reading session gives the book, handed in or not, and a finished one has no page", async () => {
    const { server, readerId, asReader, asParent } = await household(open);
    await asReader();
    const fox = await add(server, "The Fox and the Crow");
    const lion = await add(server, "The Lion and the Mouse");
    await read(server, { id: first, bookId: fox, day: "2026-03-12", scanned: true });
    await dataOf(server.finishBook(fox, { finishedAt: "2026-03-12T11:00:00.000Z" }));
    await asParent();
    const finished = await dataOf(server.getReadingOfReader(readerId));
    await asReader();
    // Started and not stopped: it gives the book, and neither a day nor a page.
    await read(server, { id: second, bookId: lion, day: "2026-03-14", stop: false });
    await asParent();
    const running = await dataOf(server.getReadingOfReader(readerId));
    const statistics = await dataOf(server.getStatisticsOfReader(readerId));

    expect(finished.bookReadLast).toMatchObject({ finished: true, book: { id: fox } });
    expect(finished.bookReadLast?.lastPage).toBeUndefined();
    expect(running.bookReadLast).toMatchObject({ finished: false, book: { id: lion } });
    expect(running.bookReadLast?.lastPage).toBeUndefined();
    expect(running.days.map(({ day }) => day)).toEqual(["2026-03-12"]);
    expect([...statistics.titles.keys()]).toEqual([fox]);
  });

  test("STAT-015 the reading sessions of a reader come newest first, handed in or not, also of one book", async () => {
    const { server, readerId, asReader, asParent } = await household(open);
    expect(await dataOf(server.listReadingSessionsOfReader(readerId, 1))).toEqual({
      readingSessions: [],
      more: false,
    });
    await asReader();
    const fox = await add(server, "The Fox and the Crow");
    const lion = await add(server, "The Lion and the Mouse");
    await read(server, { id: first, bookId: fox, day: "2026-03-12", scanned: true });
    await read(server, { id: second, bookId: lion, day: "2026-03-13", handIn: false });
    await asParent();

    const told = await dataOf(server.listReadingSessionsOfReader(readerId, 1));

    expect(told.more).toBe(false);
    expect(told.readingSessions.map(({ id, day, handedIn, book }) => [id, day, handedIn, book.id])).toEqual([
      [second, "2026-03-13", false, lion],
      [first, "2026-03-12", true, fox],
    ]);
    expect(told.readingSessions[0]?.statistics).toEqual([{ key: "reading_minutes", value: 20 }]);
    expect(told.readingSessions[1]?.statistics).toEqual(
      expect.arrayContaining([
        { key: "reading_minutes", value: 20 },
        { key: "pages", value: 1 },
      ]),
    );
    const ofFox = await dataOf(server.listReadingSessionsOfReader(readerId, 1, fox));
    expect(ofFox.readingSessions.map(({ id }) => id)).toEqual([first]);
    expect((await dataOf(server.listReadingSessionsOfReader(readerId, 1, unknown))).readingSessions).toEqual([]);
    expect(await dataOf(server.listReadingSessionsOfReader(readerId, 2))).toEqual({
      readingSessions: [],
      more: false,
    });
    expect(await server.listReadingSessionsOfReader(readerId, 0)).toEqual({
      kind: "rejected",
      code: "request_malformed",
    });
  });

  test("STAT-015 50 reading sessions are a page, and the next one holds the rest", async () => {
    const { server, readerId, asReader, asParent } = await household(open);
    await asReader();
    const bookId = await add(server, "The Fox and the Crow");
    for (let nth = 1; nth <= 51; nth += 1) {
      const id = `00000000-0000-4000-8000-${String(100 + nth).padStart(12, "0")}`;
      await read(server, { id, bookId, day: "2026-03-10" });
    }
    await asParent();

    const page = await dataOf(server.listReadingSessionsOfReader(readerId, 1));
    const next = await dataOf(server.listReadingSessionsOfReader(readerId, 2));

    expect([page.readingSessions.length, page.more]).toEqual([50, true]);
    expect([next.readingSessions.length, next.more]).toEqual([1, false]);
    // Of one start, the higher identifier first.
    expect(next.readingSessions[0]?.id).toBe("00000000-0000-4000-8000-000000000101");
  });

  test("STAT-016 STAT-017 STAT-018 the books of a reader hold their place, statistics and figures", async () => {
    const { server, readerId, asReader, asParent } = await household(open);
    await asReader();
    const lion = await add(server, "The Lion and the Mouse");
    const fox = await add(server, "The Fox and the Crow");
    const hare = await add(server, "The Hare and the Tortoise");
    const nth = (place: number): string => `00000000-0000-4000-8000-${String(200 + place).padStart(12, "0")}`;
    const reading = async (place: number, bookId: string, words: readonly string[]): Promise<void> => {
      const day = `2026-03-0${String(place)}`;
      await read(server, { id: nth(place), bookId, day, scanned: true, handIn: false, words: true });
      const unknownWords = words.map((text) => ({ text, way: "typed" as const }));
      await dataOf(
        server.completeWithoutSummary(nth(place), { completedAt: `${day}T10:20:00.000Z`, unknownWords }),
      );
    };
    for (const place of [1, 2, 3]) {
      await reading(place, lion, ["beak", "flattery"]);
    }
    for (const place of [4, 5, 6]) {
      await reading(place, fox, ["beak"]);
    }
    await asParent();

    const books = await dataOf(server.listBooksOfReader(readerId));

    expect(books.map(({ book }) => book.id)).toEqual([fox, lion, hare]);
    const [ofFox, , ofHare] = books;
    expect(ofFox).toMatchObject({ lastPage: 12 });
    expect(ofFox?.finishedAt).toBeUndefined();
    expect(ofFox?.statistics).toContainEqual({ key: "reading_sessions", value: 3 });
    // 3 words in 33, and 6 words in 33, per 1000 words in tenths.
    expect(ofFox?.figures).toEqual([{ key: "unknown_words_rate", value: 909 }]);
    expect(ofFox?.usualFigures).toEqual([{ key: "unknown_words_rate", value: 1818 }]);
    expect(ofHare).toEqual({ book: ofHare?.book, statistics: [], figures: [], usualFigures: ofHare?.usualFigures });

    await asReader();
    await dataOf(server.finishBook(fox, { finishedAt: "2026-03-08T11:00:00.000Z" }));
    await asParent();
    const [finished] = await dataOf(server.listBooksOfReader(readerId));
    expect(finished?.finishedAt).toBe("2026-03-08T11:00:00.000Z");
    expect(finished?.lastPage).toBeUndefined();
    expect(finished?.figures).toEqual(ofFox?.figures);
    expect(finished?.statistics).toEqual(ofFox?.statistics);
  });
});

test("STAT-015 STAT-018 over HTTP the reading of a reader and that of the account have handlers of their own", async () => {
  mockApi.use(...mockHouseholdHandlers(fakeStorage()));
  const readerId = await signIn(api, "bookworm");
  const bookId = await add(api, "The Fox and the Crow");
  await read(api, { id: first, bookId, day: "2026-03-12", stop: false });
  await signIn(api, "parent");

  expect((await dataOf(api.listBooksOfReader(readerId))).map(({ book }) => book.id)).toEqual([bookId]);
  expect(await dataOf(api.listBooks())).toEqual([]);
  expect((await dataOf(api.listReadingSessionsOfReader(readerId, 1))).readingSessions).toHaveLength(1);
  expect(await dataOf(api.listUnfinishedReadingSessions())).toEqual([]);
});

test("STAT-014 over HTTP the statistics of a reader and those of the account have handlers of their own", async () => {
  mockApi.use(...mockHouseholdHandlers(fakeStorage()));
  const readerId = await signIn(api, "bookworm");
  await signIn(api, "parent");

  expect((await dataOf(api.getStatisticsOfReader(readerId))).titles).toEqual(new Map());
  expect(await dataOf(api.getStatistics())).toEqual([]);
});
