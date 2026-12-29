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
}

async function read(server: Api, { id, bookId, day, scanned, stop = true, handIn = stop }: Session): Promise<void> {
  const startedAt = `${day}T10:00:00.000Z`;
  const stoppedAt = `${day}T10:20:00.000Z`;
  await dataOf(server.startReadingSession(id, { bookId, startedAt }));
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

    for (const ask of [server.getReadingOfReader, server.getStatisticsOfReader]) {
      expect(await ask(unknown)).toEqual({ kind: "rejected", code: "account_not_found" });
      expect(await ask(parentId)).toEqual({ kind: "rejected", code: "account_not_a_reader" });
    }
    await asReader();
    for (const ask of [server.getReadingOfReader, server.getStatisticsOfReader]) {
      for (const id of [readerId, parentId, unknown]) {
        expect(await ask(id)).toEqual({ kind: "rejected", code: "not_a_parent" });
      }
    }
    await server.signOut();
    expect(await server.getReadingOfReader(readerId)).toEqual({ kind: "notSignedIn" });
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
});

test("STAT-014 over HTTP the statistics of a reader and those of the account have handlers of their own", async () => {
  mockApi.use(...mockHouseholdHandlers(fakeStorage()));
  const readerId = await signIn(api, "bookworm");
  await signIn(api, "parent");

  expect((await dataOf(api.getStatisticsOfReader(readerId))).titles).toEqual(new Map());
  expect(await dataOf(api.getStatistics())).toEqual([]);
});
