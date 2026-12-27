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
  const listed = server.listFinishedBooks.bind(server);
  const scanned = server.scanPages.bind(server);
  const asked = vi.spyOn(server, "listFinishedBooks");
  const storage = fakeStorage();
  const photoStore = fakePhotoStore();
  const clock = fakeClock();
  const newId = fakeUuidSource();
  return {
    server,
    asked,
    listed,
    scanned,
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

describe("the celebrated book", () => {
  /** Hold every list back until it is released. */
  function holdLists(made: Device): () => Promise<void> {
    let release = (): void => undefined;
    const gate = new Promise<void>((resolve) => {
      release = resolve;
    });
    made.asked.mockImplementation(async () => {
      await gate;
      return made.listed();
    });
    return async () => {
      release();
      await settled();
    };
  }

  /** Read the lighthouse with a photo of a page and hand in, on the screen of the submitted reading session. */
  async function stayAfterPhoto(
    made: Device,
    { logic }: Opened,
  ): Promise<void> {
    logic.books.choose(lighthouse.id);
    logic.unfinished.open();
    logic.bookmarks.start();
    made.clock.advance(20 * minutes);
    logic.reading.stop();
    await settled();
    logic.scanning.add(pagePhoto());
    await settled();
    logic.reading.markScanned(true);
    logic.reading.changeDraft("A fox outwits a crow.");
    logic.reading.submit();
    await settled();
  }

  /** The same, and come back to the books with the fox current. */
  async function handInWithPhoto(made: Device, app: Opened): Promise<void> {
    await stayAfterPhoto(made, app);
    app.logic.view.showBooks();
    app.logic.books.choose(fox.id);
    await settled();
  }

  /** Whether the lighthouse was told, at each moment while this happens. */
  async function toldDuring(
    { logic }: Opened,
    happens: () => unknown,
  ): Promise<boolean[]> {
    const seen: boolean[] = [];
    const stop = effect(() => {
      seen.push(logic.finishedBooks.find(lighthouse.id)?.told === true);
    });
    happens();
    await settled();
    stop();
    return seen;
  }

  const found = ({ logic }: Opened) => logic.finishedBooks.find(lighthouse.id);
  const valueOf = (app: Opened, key: string): number | undefined =>
    found(app)?.statistics.find((statistic) => statistic.key === key)?.value;
  const shelfOf = ({ logic }: Opened): string[] =>
    logic.finishedBooks.finished.value.flatMap(({ statistics }) =>
      statistics.map(({ value }) => value),
    );

  test("DEVICE-015 SCREEN-090 the current book is found too, and another book that is not finished is not", async () => {
    const made = device();
    const app = await made.open();
    await finish(made, app, fox);

    expect(app.logic.finishedBooks.find(fox.id)).toEqual({
      statistics: [],
      told: true,
    });
    expect(app.logic.finishedBooks.isFinished(fox.id)).toBe(true);
    expect(found(app)).toBeNull();
  });

  test("SCREEN-088 a finish on the device is not told before the answer that follows it", async () => {
    const made = device();
    const app = await made.open();
    const release = holdLists(made);

    const seen = await toldDuring(app, async () =>
      finish(made, app, lighthouse),
    );

    expect(app.logic.reading.pendingWrites.value).toEqual([]);
    expect(found(app)).not.toBeNull();
    expect(seen).not.toContain(true);
    await release();
    expect(found(app)?.told).toBe(true);
  });

  test("DEVICE-015 a kept entry without the mark is told", async () => {
    const made = device();
    await made.open();
    made.storage.setItem(
      key,
      JSON.stringify([
        {
          bookId: lighthouse.id,
          finishedAt: "2026-03-14T10:00:00.000Z",
          statistics: [],
        },
      ]),
    );
    made.server.goDown();

    const app = await made.open();

    expect(found(app)?.told).toBe(true);
  });

  test("DEVICE-015 SCREEN-090 a whole entry stays told after a reload without a connection", async () => {
    const made = device();
    const app = await made.open();
    await handInWithPhoto(made, app);
    await finish(made, app, lighthouse);
    expect(found(app)?.told).toBe(true);
    made.server.goDown();

    const again = await made.open();

    expect(found(again)?.told).toBe(true);
    expect(valueOf(again, "pages")).toBe(1);
    expect(made.storage.getItem(key)).not.toContain("awaited");
  });

  test("SCREEN-088 a finish that is answered first is not told while a photo waits, nor until the list after it", async () => {
    const made = device();
    const unanswered = vi
      .spyOn(made.server, "scanPages")
      .mockResolvedValue({ kind: "unreachable" });
    const app = await made.open();
    await handInWithPhoto(made, app);
    await finish(made, app, lighthouse);
    expect(found(app)?.told).toBe(false);
    const shelved = shelfOf(app);
    expect(shelved).not.toEqual([]);

    const release = holdLists(made);
    unanswered.mockImplementation(made.scanned);
    // The wake waits for the held list, so it is not awaited.
    const seen = await toldDuring(app, () => void app.logic.wake());

    expect(app.logic.reading.pendingWrites.value).toEqual([]);
    expect(seen).not.toContain(true);
    expect(shelfOf(app)).toEqual(shelved);
    await release();
    expect(found(app)?.told).toBe(true);
    expect(valueOf(app, "pages")).toBe(1);
    expect(valueOf(app, "points")).toBeGreaterThan(0);
  });

  test("SCREEN-088 a finish that is answered before the hand-in is not told until the list after that", async () => {
    const made = device();
    const app = await made.open();
    const unanswered = vi
      .spyOn(made.server, "submitSummary")
      .mockResolvedValue({ kind: "failed" });
    await handInWithPhoto(made, app);
    await finish(made, app, lighthouse);
    expect(found(app)?.told).toBe(false);
    const shelved = shelfOf(app);

    const release = holdLists(made);
    unanswered.mockRestore();
    const seen = await toldDuring(app, async () => app.logic.reading.flush());

    expect(app.logic.reading.pendingWrites.value).toEqual([]);
    expect(seen).not.toContain(true);
    expect(shelfOf(app)).toEqual(shelved);
    await release();
    expect(found(app)?.told).toBe(true);
    expect(valueOf(app, "reading_sessions")).toBe(1);
  });

  test("SCREEN-088 DEVICE-015 the mark survives a reload between the answer to the complete pages and the list", async () => {
    const made = device();
    const unanswered = vi
      .spyOn(made.server, "scanPages")
      .mockResolvedValue({ kind: "unreachable" });
    const app = await made.open();
    await handInWithPhoto(made, app);
    await finish(made, app, lighthouse);
    holdLists(made);
    unanswered.mockImplementation(made.scanned);
    void app.logic.wake();
    await settled();
    expect(app.logic.reading.pendingWrites.value).toEqual([]);
    const shelved = shelfOf(app);

    made.server.goDown();
    made.asked.mockImplementation(made.listed);
    const again = await made.open();

    expect(found(again)?.told).toBe(false);
    expect(shelfOf(again)).toEqual(shelved);
    made.server.comeUp();
    await again.logic.wake();
    await settled();
    expect(found(again)?.told).toBe(true);
  });

  test("SCREEN-088 a photo removed after the pages were told is not told until the next answer, asked for once", async () => {
    const made = device();
    const app = await made.open();
    await stayAfterPhoto(made, app);
    await finish(made, app, lighthouse);
    expect(found(app)?.told).toBe(true);
    const kept = found(app)?.statistics;
    made.asked.mockClear();
    const release = holdLists(made);

    const seen = await toldDuring(app, () => {
      app.logic.scanning.remove(app.logic.scanning.photos.value[0]?.id ?? "");
    });

    expect(seen.at(-1)).toBe(false);
    // The current book stands on no shelf, so its entry is looked at.
    expect(found(app)?.statistics).toEqual(kept);
    expect(made.asked).toHaveBeenCalledTimes(1);
    await release();
    expect(found(app)?.told).toBe(true);
  });

  test("SCREEN-090 a look asks once when the list is loaded, and not while a write waits that changes it", async () => {
    const made = device();
    const app = await made.open();
    made.asked.mockClear();

    await app.logic.finishedBooks.look();
    expect(made.asked).toHaveBeenCalledTimes(1);

    made.server.goDown();
    await finish(made, app, lighthouse);
    made.asked.mockClear();
    await app.logic.finishedBooks.look();
    expect(made.asked).not.toHaveBeenCalled();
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
