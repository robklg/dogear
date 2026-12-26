import { effect } from "@preact/signals";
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
  fakeUuid,
  fakeUuidSource,
  pagePhoto,
  PASSWORD,
  settled,
} from "../test/fakes";
import { takeFaults } from "./faults";
import { createLogic, type Account, type Book } from ".";

const bookworm: Account = {
  id: "00000000-0000-4000-8000-00000000000a",
  name: "bookworm",
  role: "reader",
  bookLanguages: [],
  tier: "navigator",
  goals: ["comprehension"],
};
const storyteller: Account = { ...bookworm, id: "00000000-0000-4000-8000-00000000000c", name: "storyteller" };
const lighthouse: Book = { id: fakeBookId(1), title: "The Lighthouse Cat", language: knownLanguage("en"), hasCover: false };
const hare: Book = { ...lighthouse, id: fakeBookId(2), title: "The Tortoise and the Hare" };
const fox: Book = { ...lighthouse, id: fakeBookId(3), title: "The Fox and the Crow", pageCount: 120 };
const first = fakeUuid(1);
const minutes = 60_000;
const key = `dogear.finishedBooks.${bookworm.id}`;

/** The device of bookworm, whose current book is the fox. */
function device() {
  const server = fakeCoreServer([bookworm, storyteller], [lighthouse, hare, fox]);
  server.holdSignIn(bookworm);
  server.completeSummaries();
  const asked = vi.spyOn(server, "listFinishedBooks");
  const storage = fakeStorage();
  const photoStore = fakePhotoStore();
  const clock = fakeClock();
  const newId = fakeUuidSource();
  return {
    server,
    asked,
    storage,
    clock,
    open: async () => {
      const scheduler = fakeScheduler();
      const logic = createLogic({
        api: server,
        covers: fakeCovers,
        coverPixels: fakeCoverPixels(),
        photos: fakePhotoScaler(),
        photoStore,
        coverStore: fakeCoverStore(),
        storage,
        history: fakeHistory("/"),
        clock,
        scheduler,
        newId,
        bookLanguage: knownLanguage("en"),
        reload: () => undefined,
      });
      await logic.wake();
      await settled();
      return { logic, scheduler };
    },
  };
}

type Device = ReturnType<typeof device>;
type Opened = Awaited<ReturnType<Device["open"]>>;

/** Read a book for twenty minutes, hand in unless told otherwise, and come back to the books with the fox current. */
async function read(made: Device, { logic }: Opened, book: Book, handIn = true): Promise<void> {
  logic.books.choose(book.id);
  logic.unfinished.open();
  logic.bookmarks.start();
  made.clock.advance(20 * minutes);
  logic.reading.stop();
  await settled();
  logic.reading.markScanned(true);
  if (handIn) {
    logic.reading.changeDraft("A fox outwits a crow.");
    logic.reading.submit();
    await settled();
    logic.view.showBooks();
  } else {
    logic.view.finishLater();
  }
  logic.books.choose(fox.id);
  await settled();
}

/** The reader says a minute later that they finished the book. */
async function finish(made: Device, { logic }: Opened, book: Book): Promise<void> {
  made.clock.advance(minutes);
  logic.reading.finishBook(book.id);
  await settled();
}

const titlesOf = ({ logic }: Opened): string[] => logic.finishedBooks.finished.value.map(({ book }) => book.title);
const othersOf = ({ logic }: Opened): string[] => logic.finishedBooks.others.value.map((book) => book.title);

describe("the two shelves", () => {
  test("SCREEN-048 the books divide over both, the finished one last first, and the current book is on neither", async () => {
    const made = device();
    const app = await made.open();
    await finish(made, app, lighthouse);
    expect(titlesOf(app)).toEqual([lighthouse.title]);
    expect(othersOf(app)).toEqual([hare.title]);

    await finish(made, app, fox);
    await finish(made, app, hare);
    expect(titlesOf(app)).toEqual([hare.title, lighthouse.title]);
    expect(othersOf(app)).toEqual([]);

    app.logic.books.choose(lighthouse.id);
    expect(titlesOf(app)).toEqual([hare.title, fox.title]);
  });

  test("SCREEN-048 a finished book has its reading time and number of reading sessions, or neither", async () => {
    const made = device();
    const app = await made.open();
    await read(made, app, lighthouse);
    await finish(made, app, lighthouse);
    await finish(made, app, hare);

    expect(app.logic.finishedBooks.finished.value.map(({ statistics }) => statistics)).toEqual([
      [],
      [
        { key: "reading_minutes", value: "20 min", name: "statisticReadingTime" },
        { key: "reading_sessions", value: "1", name: "statisticReadingSession" },
      ],
    ]);
  });

  test("SCREEN-048 a listed book that the list of books lacks is left out, and no reading session gives no statistics", async () => {
    const made = device();
    made.asked.mockResolvedValue({
      kind: "confirmed",
      data: [
        { bookId: fakeBookId(9), finishedAt: "2026-03-15T10:00:00Z", statistics: [] },
        {
          bookId: hare.id,
          finishedAt: "2026-03-14T10:00:00Z",
          statistics: [
            { key: "reading_sessions", value: 0 },
            { key: "reading_minutes", value: 0 },
          ],
        },
      ],
    });

    const app = await made.open();

    expect(app.logic.finishedBooks.finished.value).toEqual([{ book: hare, statistics: [] }]);
  });

  test("SCREEN-048 before the first answer every book stands among the others", async () => {
    const made = device();
    await made.server.finishBook(lighthouse.id, { finishedAt: new Date(made.clock.now()).toISOString() });
    made.asked.mockResolvedValue({ kind: "unreachable" });

    const app = await made.open();

    expect(othersOf(app)).toEqual([lighthouse.title, hare.title]);
    expect(titlesOf(app)).toEqual([]);
  });
});

describe("what the device holds", () => {
  test("DEVICE-015 a finish counts before the core server answers, and after it without a gap", async () => {
    const made = device();
    const app = await made.open();
    made.server.goDown();
    made.asked.mockResolvedValue({ kind: "unreachable" });

    await finish(made, app, lighthouse);
    expect(app.logic.reading.pendingWrites.value).toHaveLength(1);
    expect(titlesOf(app)).toEqual([lighthouse.title]);

    const seen: string[][] = [];
    const stop = effect(() => {
      seen.push(titlesOf(app));
    });
    made.server.comeUp();
    await app.logic.wake();
    await settled();
    stop();

    expect(app.logic.reading.pendingWrites.value).toEqual([]);
    expect(seen.every((titles) => titles.includes(lighthouse.title))).toBe(true);
  });

  test("DEVICE-015 a hand-in after the finish puts the book back among the others", async () => {
    const made = device();
    const app = await made.open();
    await finish(made, app, lighthouse);
    made.server.goDown();

    made.clock.advance(minutes);
    await read(made, app, lighthouse);

    expect(titlesOf(app)).toEqual([]);
    expect(othersOf(app)).toContain(lighthouse.title);
  });

  test("DEVICE-015 a reading session that stopped before the finish leaves the book finished, and counts once handed in", async () => {
    const made = device();
    vi.spyOn(made.server, "requestAssessment").mockResolvedValue({ kind: "unreachable" });
    const app = await made.open();
    await read(made, app, lighthouse, false);
    await finish(made, app, lighthouse);
    expect(app.logic.finishedBooks.finished.value).toEqual([{ book: lighthouse, statistics: [] }]);

    app.logic.books.choose(lighthouse.id);
    app.logic.unfinished.open();
    await settled();
    app.logic.unfinished.goOn(app.logic.unfinished.sessions.value[0]?.id ?? "");
    await settled();
    app.logic.reading.changeDraft("A fox outwits a crow.");
    app.logic.reading.submit();
    await settled();
    app.logic.view.showBooks();
    app.logic.books.choose(fox.id);

    expect(app.logic.finishedBooks.finished.value[0]?.statistics.map(({ value }) => value)).toEqual(["20 min", "1"]);
  });

  test("DEVICE-015 a finish that is answered before the hand-in has its statistics once the hand-in is answered", async () => {
    const made = device();
    vi.spyOn(made.server, "requestAssessment").mockResolvedValue({ kind: "unreachable" });
    const app = await made.open();
    const unanswered = vi.spyOn(made.server, "submitSummary").mockResolvedValue({ kind: "failed" });
    await read(made, app, lighthouse);
    await finish(made, app, lighthouse);

    expect(app.logic.reading.pendingWrites.value.map((write) => write.kind)).toEqual(["summary", "pagesComplete"]);
    expect(app.logic.finishedBooks.finished.value).toEqual([{ book: lighthouse, statistics: [] }]);

    unanswered.mockRestore();
    await app.logic.reading.flush();
    await settled();

    expect(app.logic.finishedBooks.finished.value[0]?.statistics).toHaveLength(2);
  });

  test("DEVICE-015 the kept books show while the core server is unreachable", async () => {
    const made = device();
    const app = await made.open();
    await read(made, app, lighthouse);
    await finish(made, app, lighthouse);
    made.server.goDown();

    const again = await made.open();

    expect(titlesOf(again)).toEqual([lighthouse.title]);
    expect(again.logic.finishedBooks.finished.value[0]?.statistics).toHaveLength(2);
  });

  test("DEVICE-015 a sign-out removes them, and another account does not see them", async () => {
    const made = device();
    const app = await made.open();
    await finish(made, app, lighthouse);
    expect(made.storage.getItem(key)).toContain(lighthouse.id);

    await app.logic.signOut.signOut();
    await settled();
    expect(made.storage.getItem(key)).toBeNull();

    await made.server.signIn({ name: storyteller.name, password: PASSWORD });
    const other = await made.open();
    expect(titlesOf(other)).toEqual([]);
  });

  test("DEVICE-015 FAULT-001 a kept value that cannot be read counts as none, and is a fault", async () => {
    const made = device();
    const app = await made.open();
    await finish(made, app, lighthouse);
    made.storage.setItem(key, JSON.stringify([{ bookId: lighthouse.id }]));
    made.server.goDown();
    takeFaults();

    const again = await made.open();

    expect(titlesOf(again)).toEqual([]);
    expect(takeFaults()).toContainEqual({ kind: "unreadableStoredValue", value: "finishedBooks" });
  });
});

describe("when they are asked for", () => {
  /** How often the finished books are asked for while this happens. */
  async function askedDuring(made: Device, happens: () => Promise<void>): Promise<number> {
    const before = made.asked.mock.calls.length;
    await happens();
    await settled();
    return made.asked.mock.calls.length - before;
  }

  test("when the app opens and when the network returns, and not when the books screen appears again", async () => {
    const made = device();
    const app = await made.open();
    expect(made.asked).toHaveBeenCalled();

    expect(await askedDuring(made, async () => app.logic.wake())).toBe(1);
    expect(
      await askedDuring(made, async () => {
        app.logic.navigation.open("account");
        app.logic.navigation.home();
        await settled();
      }),
    ).toBe(0);
  });

  test("after an answered finish, hand-in, message that the pages are complete and stated reading time", async () => {
    const made = device();
    const app = await made.open();

    expect(await askedDuring(made, async () => finish(made, app, hare))).toBe(1);

    const told = vi.spyOn(made.server, "requestAssessment").mockResolvedValue({ kind: "unreachable" });
    made.server.nextScanShows(12);
    expect(await askedDuring(made, async () => read(made, app, lighthouse))).toBe(1);
    told.mockRestore();
    expect(await askedDuring(made, async () => app.logic.wake())).toBe(2);
    expect(
      await askedDuring(made, async () => {
        app.logic.reading.stateTime(app.logic.reading.sessions.value[0]?.id ?? first, 5);
        await settled();
      }),
    ).toBe(1);
  });

  test("after a deletion, which takes a finished book off its shelf before the answer", async () => {
    const made = device();
    const app = await made.open();
    await finish(made, app, lighthouse);
    made.asked.mockClear();
    let answer = (): void => undefined;
    made.asked.mockImplementation(
      async () =>
        new Promise((resolve) => {
          answer = () => {
            resolve({ kind: "confirmed", data: [] });
          };
        }),
    );

    app.logic.deletion.ask(lighthouse.id);
    await app.logic.deletion.confirm();
    await settled();

    expect(made.asked).toHaveBeenCalledTimes(1);
    expect(titlesOf(app)).toEqual([]);

    answer();
    await settled();
    expect(made.storage.getItem(key)).not.toContain(lighthouse.id);
  });
});

test("a photo of pages does not ask for the finished books", async () => {
  const made = device();
  const app = await made.open();
  app.logic.unfinished.open();
  app.logic.bookmarks.start();
  app.logic.reading.stop();
  await settled();
  const before = made.asked.mock.calls.length;

  app.logic.scanning.add(pagePhoto());
  await settled();

  expect(made.asked.mock.calls.length).toBe(before);
});
