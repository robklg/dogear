import { expect, test } from "vitest";

import { knownLanguage } from "../mock/language";
import {
  fakeClock,
  fakeCoverPixels,
  fakeCovers,
  fakeCoverStore,
  fakeHistory,
  fakePhotoScaler,
  fakePhotoStore,
  fakeScheduler,
  fakeStorage,
  fakeUuidSource,
  PASSWORD,
  settled,
  type FakeCoreServer,
} from "../test/fakes";
import { child, householdServer, otherParent, read, sibling, storyteller } from "../test/reader";
import { createLogic, type Account, type Api, type Logic, type ShownOverview } from ".";
import type { BookReadLast, ReadingOverview } from "./ports";
import { shownOverview } from "./reader-overview";

// The fake clock starts on Saturday 14 March 2026.
const looking = { today: "2026-03-14", locale: "en", coverOf: (bookId: string) => `/covers/${bookId}` };

const book: BookReadLast["book"] = {
  id: "00000000-0000-4000-8000-000000000001",
  title: "The Fox and the Crow",
  author: "Aesop",
  language: knownLanguage("en"),
  pageCount: 48,
  hasCover: true,
};

function overview(answer: Partial<ReadingOverview>): Extract<ShownOverview, { kind: "reading" }> {
  const shown = shownOverview({ days: [{ day: "2026-03-14", minutes: 20 }], ...answer }, looking);
  if (shown.kind !== "reading") {
    throw new Error("The overview has no reading.");
  }
  return shown;
}

function week(shown: ReturnType<typeof overview>): readonly string[] {
  return shown.week.map(({ key, value }) => `${key} ${value}`);
}

test("SCREEN-100 today tells the reading time, or less than a minute, or that none is saved", () => {
  expect(overview({}).today).toEqual({ message: "readerReadToday", values: { time: "20 minutes" } });
  expect(overview({ days: [{ day: "2026-03-14", minutes: 0 }] }).today.message).toBe("readerReadTodayUnderMinute");
  const yesterday = overview({
    days: [{ day: "2026-03-13", minutes: 20 }],
    streak: { days: 3, lastDay: "2026-03-13" },
  });
  expect(yesterday.today.message).toBe("readerNotToday");
  expect(yesterday.streak).toEqual({ message: "readerStreakMany", values: { count: "3" } });
});

test("SCREEN-100 a streak that is over is not told, and one day has its own text", () => {
  expect(overview({ streak: { days: 3, lastDay: "2026-03-12" } }).streak).toBeNull();
  expect(overview({ streak: { days: 1, lastDay: "2026-03-14" } }).streak?.message).toBe("readerStreakOne");
  expect(overview({}).streak).toBeNull();
});

test("SCREEN-100 the week starts on Monday, and one without reading shows zeros", () => {
  expect(week(overview({ days: [{ day: "2026-03-08", minutes: 30 }] }))).toEqual([
    "days_read 0",
    "reading_minutes 0 min",
  ]);
  expect(week(overview({ days: [{ day: "2026-03-09", minutes: 30 }] }))).toEqual([
    "days_read 1",
    "reading_minutes 30 min",
  ]);
});

test.each<[string, Partial<BookReadLast> & { pageCount?: number | null }, string | null]>([
  ["a page of the page count", { lastPage: 12 }, "readerBookPageOf"],
  ["no page count", { lastPage: 12, pageCount: null }, "readerBookPage"],
  ["a page count below the page", { lastPage: 60 }, "readerBookPage"],
  ["a finished book", { finished: true }, "readerBookFinished"],
  ["no page", {}, null],
])("SCREEN-100 the book read last with %s", (_name, { pageCount, ...over }, message) => {
  const { pageCount: own, ...rest } = book;
  const count = pageCount === null ? undefined : own;
  const shownBook = overview({
    bookReadLast: {
      book: { ...rest, ...(count === undefined ? {} : { pageCount: count }) },
      finished: false,
      ...over,
    },
  }).book;

  expect(shownBook?.title).toBe("The Fox and the Crow");
  expect(shownBook?.author).toBe("Aesop");
  expect(shownBook?.cover).toBe(`/covers/${book.id}`);
  expect(shownBook?.place?.message ?? null).toBe(message);
});

test("SCREEN-100 a book without a cover or an author has neither", () => {
  const { id, title, language } = book;
  const bare = { id, title, language, hasCover: false };
  const shownBook = overview({ bookReadLast: { book: bare, finished: false } }).book;

  expect(shownBook).toMatchObject({ cover: null, author: null });
});

test("SCREEN-100 a reader without a reading session has one line", () => {
  expect(shownOverview({ days: [] }, looking)).toEqual({ kind: "none" });
});

interface Device {
  readonly server: FakeCoreServer;
  readonly logic: Logic;
  readonly clock: ReturnType<typeof fakeClock>;
  readonly scheduler: ReturnType<typeof fakeScheduler>;
  readonly history: ReturnType<typeof fakeHistory>;
  /** How often each was asked for. */
  readonly asked: { accounts: number; reading: number };
}

interface Opening {
  readonly path?: string;
  readonly storage?: ReturnType<typeof fakeStorage>;
  /** Operations in place of those of the server. */
  readonly over?: Partial<Api>;
  readonly server?: FakeCoreServer;
}

function open({ path = "/household/reader", storage = chosen(), over = {}, server = householdServer() }: Opening = {}): Device {
  const asked = { accounts: 0, reading: 0 };
  const api: Api = {
    ...server,
    listAccounts: async () => {
      asked.accounts += 1;
      return server.listAccounts();
    },
    getReadingOfReader: async (readerId) => {
      asked.reading += 1;
      return server.getReadingOfReader(readerId);
    },
    ...over,
  };
  const history = fakeHistory(path);
  const clock = fakeClock();
  const scheduler = fakeScheduler();
  const logic = createLogic({
    api,
    covers: fakeCovers,
    photos: fakePhotoScaler(),
    photoStore: fakePhotoStore(),
    coverStore: fakeCoverStore(),
    coverPixels: fakeCoverPixels(),
    storage,
    history,
    clock,
    scheduler,
    newId: fakeUuidSource(),
    bookLanguage: knownLanguage("en"),
    reload: () => undefined,
  });
  history.onMove(logic.navigation.follow);
  return { server, logic, clock, scheduler, history, asked };
}

/** A storage that holds the choice of a reader by a parent. */
function chosen(reader: Account = child, parent: Account = storyteller, storage = fakeStorage()): ReturnType<typeof fakeStorage> {
  storage.setItem(`dogear.chosenReader.${parent.id}`, JSON.stringify({ readerId: reader.id }));
  return storage;
}

async function signIn({ logic }: Device, account: Account = storyteller): Promise<void> {
  await logic.signIn.signIn({ name: account.name, password: PASSWORD });
  await settled();
  await settled();
}

async function openSignedIn(opening: Opening = {}): Promise<Device> {
  const device = open(opening);
  await signIn(device);
  return device;
}

function todayOf({ logic }: Device): string | null {
  const shown = logic.readerOverview.shown.value;
  return shown?.kind === "reading" ? shown.today.message : (shown?.kind ?? null);
}

/** Leave the screen of the reader and come back to it. */
async function lookAgain({ logic, history }: Device): Promise<void> {
  logic.navigation.open("readerSettings");
  logic.navigation.back();
  await history.moved();
  await settled();
}

test("SCREEN-100 the day changes between two looks, and the second asks again", async () => {
  const server = householdServer();
  await read(server, child, { day: "2026-03-14" });
  const device = await openSignedIn({ server });
  expect(todayOf(device)).toBe("readerReadToday");
  const before = device.asked.reading;

  device.clock.advance(24 * 60 * 60 * 1000);
  await lookAgain(device);

  expect(device.asked.reading).toBeGreaterThan(before);
  expect(todayOf(device)).toBe("readerNotToday");
});

test("SCREEN-100 awaited, then out of reach, and it shows without a tap once the server returns", async () => {
  const server = householdServer();
  await read(server, child, { day: "2026-03-14" });
  let down = true;
  const device = open({
    server,
    over: { getReadingOfReader: async (id) => (down ? { kind: "unreachable" } : server.getReadingOfReader(id)) },
  });
  expect(device.logic.readerOverview.notice.value).toBe("readerReadingAwaited");
  await signIn(device);

  expect(device.logic.readerOverview.notice.value).toBe("readerReadingOffline");
  expect(device.logic.readerOverview.shown.value).toBeNull();

  down = false;
  device.scheduler.runNext();
  await settled();

  expect(todayOf(device)).toBe("readerReadToday");
  expect(device.logic.readerOverview.notice.value).toBeNull();
});

test("SCREEN-100 a refusal says that the reading is out of reach", async () => {
  const device = await openSignedIn({
    over: { getReadingOfReader: async () => Promise.resolve({ kind: "rejected", code: "account_not_found" }) },
  });

  expect(device.logic.readerOverview.notice.value).toBe("readerReadingOffline");
});

test("SCREEN-100 a value that was shown stays through an outage", async () => {
  const server = householdServer();
  await read(server, child, { day: "2026-03-14" });
  let down = false;
  const device = await openSignedIn({
    server,
    over: { getReadingOfReader: async (id) => (down ? { kind: "unreachable" } : server.getReadingOfReader(id)) },
  });

  down = true;
  await device.logic.wake();

  expect(todayOf(device)).toBe("readerReadToday");
  expect(device.logic.readerOverview.notice.value).toBeNull();
});

test("SCREEN-100 an answer of an earlier day is not told as the state of today", async () => {
  const server = householdServer();
  await read(server, child, { day: "2026-03-14" });
  let down = false;
  const device = await openSignedIn({
    server,
    over: { getReadingOfReader: async (id) => (down ? { kind: "unreachable" } : server.getReadingOfReader(id)) },
  });

  down = true;
  device.clock.advance(24 * 60 * 60 * 1000);
  await device.logic.wake();

  expect(device.logic.readerOverview.shown.value).toBeNull();
  expect(device.logic.readerOverview.notice.value).toBe("readerReadingOffline");

  down = false;
  device.scheduler.runNext();
  await settled();

  expect(todayOf(device)).toBe("readerNotToday");
  expect(device.logic.readerOverview.notice.value).toBeNull();
});

test("SCREEN-100 opened offline, the screen says so once and shows the reader when the network is back", async () => {
  const server = householdServer();
  await read(server, child, { day: "2026-03-14" });
  const storage = chosen();
  storage.setItem("dogear.account", JSON.stringify(storyteller));
  server.holdSignIn(storyteller);
  server.goDown();
  const device = open({ server, storage });
  await device.logic.wake();
  await settled();
  expect(device.logic.household.notice.value).toBe("householdUnreachable");
  expect(device.logic.household.reader.value).toBeNull();

  server.comeUp();
  await device.logic.wake();
  await settled();
  await settled();

  expect(device.asked.accounts).toBe(1);
  expect(todayOf(device)).toBe("readerReadToday");
});

test("SCREEN-100 wake asks for the accounts once where the sign-in was confirmed and none are held", async () => {
  let down = true;
  const server = householdServer();
  let asked = 0;
  const device = await openSignedIn({
    server,
    over: {
      listAccounts: async () => {
        asked += 1;
        return down ? { kind: "unreachable" } : server.listAccounts();
      },
    },
  });
  expect(asked).toBe(1);

  down = false;
  await Promise.all([device.logic.wake(), device.logic.wake()]);
  await settled();
  expect(asked).toBe(2);

  await device.logic.wake();
  expect(asked).toBe(2);
});

test("SCREEN-100 wake asks for no accounts while another screen shows", async () => {
  const device = await openSignedIn({ path: "/" });

  await device.logic.wake();
  await settled();

  expect(device.asked).toEqual({ accounts: 0, reading: 0 });
});

test("SCREEN-100 another reader shows nothing of the one before, also when an earlier answer comes late", async () => {
  const server = householdServer();
  await read(server, child, { day: "2026-03-14" });
  let answerLate: (() => void) | null = null;
  const device = await openSignedIn({
    server,
    over: {
      getReadingOfReader: async (id) => {
        if (id === child.id) {
          await new Promise<void>((resolve) => {
            answerLate = resolve;
          });
        }
        return server.getReadingOfReader(id);
      },
    },
  });

  device.logic.navigation.back();
  await device.history.moved();
  device.logic.household.choose(sibling.id);
  await settled();
  expect(todayOf(device)).toBeNull();

  (answerLate as (() => void) | null)?.();
  await settled();
  expect(todayOf(device)).toBe("none");
});

test("SCREEN-100 another parent who signs in on the device sees nothing of before", async () => {
  const server = householdServer();
  await read(server, child, { day: "2026-03-14" });
  let down = false;
  const storage = chosen(child, storyteller);
  chosen(child, otherParent, storage);
  const device = await openSignedIn({
    server,
    storage,
    over: { getReadingOfReader: async (id) => (down ? { kind: "unreachable" } : server.getReadingOfReader(id)) },
  });
  expect(todayOf(device)).toBe("readerReadToday");

  down = true;
  server.endSignIn();
  device.logic.signIn.expire();
  await settled();
  await signIn(device, otherParent);

  expect(device.logic.readerOverview.shown.value).toBeNull();
});

test("SCREEN-100 nothing is asked while another screen shows, before the sign-in is confirmed or for a reader", async () => {
  const elsewhere = await openSignedIn({ path: "/household/reader/settings" });
  expect(elsewhere.asked.reading).toBe(0);

  const server = householdServer();
  server.holdSignIn(storyteller);
  server.goDown();
  const storage = chosen();
  storage.setItem("dogear.account", JSON.stringify(storyteller));
  const unconfirmed = open({ server, storage });
  await unconfirmed.logic.wake();
  await settled();
  expect(unconfirmed.asked.reading).toBe(0);

  const reader = open();
  await signIn(reader, child);
  expect(reader.asked.reading).toBe(0);
});

test("SCREEN-100 an answer of not signed in shows the sign-in screen", async () => {
  const device = await openSignedIn({
    over: { getReadingOfReader: async () => Promise.resolve({ kind: "notSignedIn" }) },
  });

  expect(device.logic.view.screen.value).toBe("signIn");
});

test("SCREEN-101 after the overview and the graphs the device holds nothing of them", async () => {
  const server = householdServer();
  await read(server, child, { day: "2026-03-14" });
  const storage = chosen();
  const written = new Map<string, string>();
  const setItem = storage.setItem;
  storage.setItem = (key, value) => {
    written.set(key, value);
    setItem(key, value);
  };
  const device = await openSignedIn({ server, storage });
  device.logic.navigation.open("readerGraphs");
  await settled();
  device.logic.readerGraphs.chooseAverage("10");
  expect(device.logic.readerGraphs.shown.value).not.toBeNull();

  expect([...written.values()].filter((value) => value.includes("The Fox") || value.includes("minutes"))).toEqual([]);
});

test("SCREEN-101 the average of the graphs of a reader is that of the own statistics of the parent", async () => {
  const server = householdServer();
  await read(server, child, { day: "2026-03-14" });
  await read(server, storyteller, { day: "2026-03-14" });
  const device = await openSignedIn({ server });
  device.logic.navigation.open("readerGraphs");
  await settled();
  device.logic.readerGraphs.chooseAverage("10");

  device.logic.navigation.open("statistics");
  await settled();

  expect(device.logic.statisticsOverTime.shown.value?.averageOver).toBe(10);
});

test("SCREEN-101 the path of the graphs goes back to the reader, and a reload keeps them", async () => {
  const storage = chosen();
  const device = await openSignedIn({ storage, path: "/household/reader/graphs" });
  expect(device.logic.view.screen.value).toBe("readerGraphs");
  expect(device.logic.household.reader.value?.name).toBe("Bookworm");

  device.logic.navigation.back();
  await device.history.moved();
  expect(device.logic.view.screen.value).toBe("householdReader");
});

test("SCREEN-101 a reader on the path of the graphs sees the books, and a parent without a choice the household", async () => {
  const reader = open({ path: "/household/reader/graphs" });
  await signIn(reader, child);
  await reader.history.moved();
  expect(reader.logic.view.screen.value).toBe("books");

  const unchosen = await openSignedIn({ path: "/household/reader/graphs", storage: fakeStorage() });
  expect(unchosen.logic.view.screen.value).toBe("household");
});

test("SCREEN-101 signed out, the path of the graphs stays until the parent signed in", async () => {
  const device = open({ path: "/household/reader/graphs" });
  await device.logic.wake();
  await settled();
  expect(device.logic.view.screen.value).toBe("signIn");
  expect(device.history.entry().path).toBe("/household/reader/graphs");

  await signIn(device);

  expect(device.history.entry().path).toBe("/household/reader/graphs");
  expect(device.logic.view.screen.value).toBe("readerGraphs");
});
