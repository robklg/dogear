import { describe, expect, test } from "vitest";

import { RETELLING } from "../mock/core-server";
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
const fox: Book = { ...lighthouse, id: fakeBookId(2), title: "The Fox and the Crow", pageCount: 120 };
const first = fakeUuid(1);
const minutes = 60_000;

/** The device of bookworm, whose current book is the fox. */
function device(book: Book = fox, summaries: "complete" | "questioned" = "complete") {
  const server = fakeCoreServer([bookworm, storyteller], [lighthouse, book]);
  server.holdSignIn(bookworm);
  // Without this a question stays open after each reading session with a photo, and holds its retelling back.
  if (summaries === "complete") {
    server.completeSummaries();
  }
  const storage = fakeStorage();
  const photoStore = fakePhotoStore();
  const clock = fakeClock();
  const newId = fakeUuidSource();
  return {
    server,
    storage,
    clock,
    open: async (path = "/") => {
      const scheduler = fakeScheduler();
      const history = fakeHistory(path);
      const logic = createLogic({
        api: server,
        covers: fakeCovers,
        photos: fakePhotoScaler(),
        photoStore,
        coverStore: fakeCoverStore(),
        coverPixels: fakeCoverPixels(),
        storage,
        history,
        clock,
        scheduler,
        newId,
        bookLanguage: knownLanguage("en"),
        reload: () => undefined,
      });
      history.onMove(logic.navigation.follow);
      await logic.wake();
      await settled();
      return { logic, history, scheduler };
    },
  };
}

type Device = ReturnType<typeof device>;
type Opened = Awaited<ReturnType<Device["open"]>>;

interface Choices {
  /** The number of the page on the photo. Without it the reader takes no photo. */
  readonly page?: number;
  readonly handIn?: boolean;
}

/** Read the current book for twenty minutes, hand in and go back to the books. */
async function read(made: Device, { logic }: Opened, { page, handIn = true }: Choices = {}): Promise<void> {
  logic.unfinished.open();
  if (logic.view.screen.value === "book") {
    logic.bookmarks.start();
  }
  made.clock.advance(20 * minutes);
  logic.reading.stop();
  await settled();
  if (page !== undefined) {
    made.server.nextScanShows(page);
    logic.scanning.add(pagePhoto());
    await settled();
  }
  logic.reading.markScanned(true);
  if (handIn) {
    logic.reading.changeDraft("A fox outwits a crow.");
    logic.reading.submit();
    await settled();
    logic.view.showBooks();
  } else {
    logic.view.finishLater();
  }
  await settled();
}

describe("opening a book", () => {
  test("SCREEN-035 a book that was never read in opens on its screen, where reading starts", async () => {
    const app = await device().open();

    app.logic.unfinished.open();

    expect(app.logic.view.screen.value).toBe("book");
    expect(app.logic.bookmarks.shown.value).toBeNull();
    app.logic.bookmarks.start();
    expect(app.logic.view.screen.value).toBe("reading");
  });

  test("SCREEN-035 a book with a bookmark tells the page, the day, the time and what happened", async () => {
    const made = device();
    const app = await made.open();
    await read(made, app, { page: 41 });

    app.logic.unfinished.open();
    await settled();

    expect(app.logic.view.screen.value).toBe("book");
    expect(app.logic.bookmarks.shown.value).toMatchObject({
      page: { message: "pageProgress", values: { page: "41", count: "120" } },
      readFor: { message: "readFor", values: { time: "20 minutes" } },
      retelling: RETELLING,
      notice: null,
    });
    expect(app.logic.bookmarks.shown.value?.moment).toContain("March 14");
  });

  test.each([
    { pageCount: undefined, told: "without a count" },
    { pageCount: 30, told: "with a count below the page" },
  ])("SCREEN-035 the page stands alone $told", async ({ pageCount }) => {
    const { pageCount: ignored, ...rest } = fox;
    const made = device(pageCount === undefined ? rest : { ...rest, pageCount });
    const app = await made.open();
    await read(made, app, { page: 41 });

    app.logic.unfinished.open();

    expect(ignored).toBe(120);
    expect(app.logic.bookmarks.shown.value?.page).toEqual({ message: "bookPage", values: { page: "41" } });
  });

  test("SCREEN-035 without a photo there is the day and the time, and nothing to tell", async () => {
    const made = device();
    const app = await made.open();
    await read(made, app);

    app.logic.unfinished.open();
    await settled();

    expect(app.logic.bookmarks.shown.value).toMatchObject({ page: null, retelling: null, notice: null });
    expect(made.server.retellingsAsked).toEqual([]);
  });

  test("SCREEN-035 SCREEN-030 a book shows its bookmark and its unfinished reading session on one screen", async () => {
    const made = device();
    const app = await made.open();
    await read(made, app);
    await read(made, app, { handIn: false });

    app.logic.unfinished.open();

    expect(app.logic.view.screen.value).toBe("book");
    expect(app.logic.bookmarks.shown.value).not.toBeNull();
    expect(app.logic.unfinished.sessions.value).toHaveLength(1);
  });

  test("SCREEN-035 a book that is marked as finished opens without a bookmark", async () => {
    const made = device();
    const app = await made.open();
    await read(made, app);
    made.clock.advance(minutes);

    app.logic.reading.finishBook(fox.id);
    await settled();
    app.logic.unfinished.open();

    expect(app.logic.view.screen.value).toBe("book");
    expect(app.logic.bookmarks.shown.value).toBeNull();
  });

  test("SCREEN-035 starting from the book leads back to the books", async () => {
    const made = device();
    const app = await made.open();
    await read(made, app);
    app.logic.unfinished.open();

    app.logic.bookmarks.start();
    await settled();

    expect(app.logic.view.screen.value).toBe("reading");
    expect(app.logic.navigation.route.value).toBe("books");
  });

  test("SCREEN-035 the book stays after a reload", async () => {
    const made = device();
    await read(made, await made.open(), { page: 41 });

    const again = await made.open("/books/current");

    expect(again.logic.view.screen.value).toBe("book");
  });

  test("SCREEN-035 a reload on the book learns of a reading session that another device left unfinished", async () => {
    const made = device();
    await read(made, await made.open());
    await made.server.startReadingSession("00000000-0000-4000-8000-0000000000e1", {
      bookId: fox.id,
      startedAt: new Date(made.clock.now()).toISOString(),
    });

    const again = await made.open("/books/current");

    expect(again.logic.view.screen.value).toBe("book");
    expect(again.logic.unfinished.sessions.value).toHaveLength(1);
  });

  test("SCREEN-035 the path of a book without a bookmark shows the book", async () => {
    const app = await device().open("/books/current");
    await app.history.moved();

    expect(app.logic.view.screen.value).toBe("book");
    expect(app.history.entry().path).toBe("/books/current");
  });

  test("SCREEN-035 the path of a book shows the books where there is none", async () => {
    const made = device();
    for (const { id } of [...made.server.books]) {
      await made.server.deleteBook(id);
    }
    const app = await made.open("/books/current");
    await app.history.moved();

    expect(app.logic.view.screen.value).toBe("books");
    expect(app.history.entry().path).toBe("/");
  });

  test("SCREEN-039 the path of the questions of a book without a bookmark shows the book", async () => {
    const app = await device().open("/books/current/questions");
    await app.history.moved();

    expect(app.logic.view.screen.value).toBe("book");
    expect(app.logic.navigation.route.value).toBe("book");
  });
});

/** The next reading session of the current book, started from its screen. */
async function startNext(made: Device, { logic }: Opened): Promise<void> {
  made.clock.advance(minutes);
  logic.unfinished.open();
  logic.bookmarks.start();
  await settled();
}

const STARTED_AT_41 = { message: "scanStart", values: { page: "41" } };

describe("the page of the start", () => {
  test("SCAN-044 the last page of the bookmark is the likely start, also after reading on", async () => {
    const made = device();
    const app = await made.open();
    await read(made, app, { page: 41 });

    await startNext(made, app);
    expect(app.logic.bookmarks.startNote.value).toEqual(STARTED_AT_41);

    made.clock.advance(20 * minutes);
    app.logic.reading.stop();
    await settled();
    expect(app.logic.bookmarks.startNote.value).toEqual(STARTED_AT_41);
    app.logic.reading.readOn();
    await settled();
    expect(app.logic.bookmarks.startNote.value).toEqual(STARTED_AT_41);
  });

  test("SCAN-044 the likely start is told also while the timer is paused", async () => {
    const made = device();
    const app = await made.open();
    await read(made, app, { page: 41 });
    await startNext(made, app);

    app.logic.reading.pause();
    await settled();

    expect(app.logic.reading.session.value.kind).toBe("paused");
    expect(app.logic.bookmarks.startNote.value).toEqual(STARTED_AT_41);
  });

  test("SCAN-044 no bookmark and a bookmark without a page number tell nothing", async () => {
    const made = device();
    const app = await made.open();
    app.logic.unfinished.open();
    app.logic.bookmarks.start();
    expect(app.logic.bookmarks.startNote.value).toBeNull();

    made.clock.advance(20 * minutes);
    app.logic.reading.stop();
    app.logic.reading.markScanned(true);
    app.logic.reading.changeDraft("A fox.");
    app.logic.reading.submit();
    await settled();
    app.logic.view.showBooks();
    await startNext(made, app);

    expect(app.logic.bookmarks.has.value).toBe(true);
    expect(app.logic.bookmarks.startNote.value).toBeNull();
  });

  test("SCAN-044 a finished book tells nothing", async () => {
    const made = device();
    const app = await made.open();
    await read(made, app, { page: 41 });
    made.clock.advance(minutes);
    app.logic.reading.finishBook(fox.id);
    await settled();

    await startNext(made, app);

    expect(app.logic.bookmarks.startNote.value).toBeNull();
  });

  test.each([
    ["exactly at the start", 0, STARTED_AT_41],
    ["a moment after the start", 1, null],
  ])("SCAN-044 a bookmark that stopped %s", async (_when, later, told) => {
    const made = device();
    const app = await made.open();
    // A reading session that waits while another one is handed in.
    app.logic.unfinished.open();
    app.logic.bookmarks.start();
    made.clock.advance(minutes);
    app.logic.reading.stop();
    await settled();
    app.logic.view.finishLater();
    await settled();
    const session = app.logic.reading.session.value;
    expect(session.kind).not.toBe("reading");
    const startedAt = made.clock.now() - minutes;
    made.server.listBookmarks = async () =>
      Promise.resolve({
        kind: "confirmed",
        data: [
          {
            bookId: fox.id,
            readingSessionId: fakeUuid(99),
            startedAt: new Date(startedAt - minutes).toISOString(),
            stoppedAt: new Date(startedAt + later).toISOString(),
            lastPage: 41,
            hasStory: false,
          },
        ],
      });
    await app.logic.bookmarks.wake();
    app.logic.unfinished.open();
    app.logic.unfinished.goOn(app.logic.unfinished.sessions.value[0]?.id ?? "");
    await settled();

    expect(app.logic.bookmarks.startNote.value).toEqual(told);
  });

  test("SCAN-044 the bookmark of another book tells nothing", async () => {
    const made = device();
    const app = await made.open();
    await read(made, app, { page: 41 });
    made.clock.advance(minutes);

    app.logic.reading.start(lighthouse.id);
    await settled();

    expect(app.logic.bookmarks.startNote.value).toBeNull();
  });

  test("SCAN-044 without a connection the device tells it from what it keeps", async () => {
    const made = device();
    const app = await made.open();
    await read(made, app, { page: 41 });
    made.server.goDown();

    const again = await made.open();
    await startNext(made, again);

    expect(again.logic.bookmarks.startNote.value).toEqual(STARTED_AT_41);
  });
});

describe("the retelling", () => {
  test("SCREEN-036 it is asked for when the books show the book, and once", async () => {
    const made = device();
    const app = await made.open();
    await read(made, app, { page: 41 });

    app.logic.unfinished.open();
    await settled();
    app.logic.navigation.back();
    await settled();

    expect(made.server.retellingsAsked).toEqual([`${first} en`]);
  });

  test.each([
    { answer: "awaited" as const, notice: "retellingAwaited" },
    { answer: "unavailable" as const, notice: null },
  ])("SCREEN-036 reading starts while the retelling is $answer", async ({ answer, notice }) => {
    const made = device();
    made.server.setRetellings(answer);
    const app = await made.open();
    await read(made, app, { page: 41 });
    app.logic.unfinished.open();
    await settled();
    expect(app.logic.bookmarks.shown.value).toMatchObject({ retelling: null, notice });

    app.logic.bookmarks.start();

    expect(app.logic.view.screen.value).toBe("reading");
  });

  test("SCREEN-036 another language of the app asks for the other retelling", async () => {
    const made = device();
    const app = await made.open();
    await read(made, app, { page: 41 });

    await app.logic.appLanguageEditor.choose("nl");
    await settled();

    expect(made.server.retellingsAsked).toEqual([`${first} en`, `${first} nl`]);
  });

  test("SCREEN-035 without page numbers the words stand for the page", async () => {
    const made = device();
    const app = await made.open();
    app.logic.bookmarks.start();
    app.logic.reading.stop();
    await settled();
    made.server.nextScanHasNoNumber("runsOn");
    app.logic.scanning.add(pagePhoto());
    await settled();
    app.logic.reading.markScanned(true);
    app.logic.reading.changeDraft("A fox.");
    app.logic.reading.submit();
    await settled();
    app.logic.view.showBooks();
    await settled();

    expect(app.logic.bookmarks.shown.value?.page).toEqual({ message: "wordsRead", values: { words: "11" } });
  });

  test("SCREEN-036 a retelling that keeps failing is asked for three times and then left", async () => {
    const made = device();
    made.server.setRetellings("unavailable");
    const app = await made.open();
    await read(made, app, { page: 41 });

    for (let retry = 0; retry < 10; retry += 1) {
      app.scheduler.runNext();
      await settled();
    }

    expect(made.server.retellingsAsked).toHaveLength(3);
  });

  test("SCREEN-036 no retelling is asked for while the reader reads", async () => {
    const made = device();
    made.server.setRetellings("awaited");
    const app = await made.open();
    await read(made, app, { page: 41 });
    app.logic.unfinished.open();
    app.logic.bookmarks.start();
    await settled();
    const asked = made.server.retellingsAsked.length;

    for (let retry = 0; retry < 5; retry += 1) {
      app.scheduler.runNext();
      await settled();
    }

    expect(made.server.retellingsAsked).toHaveLength(asked);
  });

  test("SCREEN-036 it arrives while the book is open", async () => {
    const made = device();
    made.server.setRetellings("awaited");
    const app = await made.open();
    await read(made, app, { page: 41 });
    app.logic.unfinished.open();
    await settled();

    made.server.setRetellings("written");
    // All that waits, the retry of the retelling among it.
    for (let waiting = app.scheduler.delays().length; waiting > 0; waiting -= 1) {
      app.scheduler.runNext();
    }
    await settled();

    expect(app.logic.bookmarks.shown.value).toMatchObject({ retelling: RETELLING, notice: null });
  });

  test("RETELL-004 none is asked for while a question waits for its answer", async () => {
    const made = device(fox, "questioned");
    const app = await made.open();
    await read(made, app, { page: 41 });
    await app.logic.quiz.refresh();
    const asked = made.server.retellingsAsked.length;
    app.logic.view.showBooks();
    app.logic.unfinished.open();
    await settled();

    expect(app.logic.bookmarks.shown.value).toMatchObject({ hasOpenQuestions: true, retelling: null, notice: null });
    expect(made.server.retellingsAsked).toHaveLength(asked);
  });
});

describe("the device", () => {
  test("DEVICE-013 without the core server and with nothing kept, a book opens and can be started", async () => {
    const made = device();
    await read(made, await made.open());
    made.storage.removeItem(`dogear.bookmarks.${bookworm.id}`);
    made.server.goDown();
    const app = await made.open();

    app.logic.unfinished.open();
    expect(app.logic.view.screen.value).toBe("book");
    app.logic.bookmarks.start();

    expect(app.logic.view.screen.value).toBe("reading");
  });

  test("DEVICE-013 an answer that was asked for before a hand-in takes nothing back", async () => {
    const made = device();
    const app = await made.open();
    await read(made, app);
    made.server.pause();
    app.logic.bookmarks.show();
    made.clock.advance(minutes);

    await read(made, app, { page: 41 });
    made.server.resume();
    await settled();

    expect(app.logic.bookmarks.shown.value?.page).toMatchObject({ values: { page: "41" } });
  });

  test("DEVICE-013 the bookmark and the retelling are there without the core server", async () => {
    const made = device();
    const app = await made.open();
    await read(made, app, { page: 41 });
    app.logic.unfinished.open();
    await settled();
    made.server.goDown();

    const again = await made.open();
    again.logic.unfinished.open();

    expect(again.logic.view.screen.value).toBe("book");
    expect(again.logic.bookmarks.shown.value).toMatchObject({ retelling: RETELLING });
  });

  test("DEVICE-013 a reading session handed in offline counts at once, and keeps counting after a reload", async () => {
    const made = device();
    const app = await made.open();
    made.server.goDown();

    await read(made, app);
    app.logic.unfinished.open();
    expect(app.logic.view.screen.value).toBe("book");

    const again = await made.open();
    again.logic.unfinished.open();
    expect(again.logic.view.screen.value).toBe("book");
  });

  test("DEVICE-013 a book finished offline has no bookmark at once", async () => {
    const made = device();
    const app = await made.open();
    await read(made, app);
    made.clock.advance(minutes);
    made.server.goDown();

    app.logic.reading.finishBook(fox.id);
    app.logic.unfinished.open();

    expect(app.logic.view.screen.value).toBe("book");
    expect(app.logic.bookmarks.shown.value).toBeNull();
  });

  test("DEVICE-013 a hand-in that the core server refuses is no bookmark", async () => {
    const made = device();
    const app = await made.open();
    made.server.rejectNext("summary", "summary_too_long");

    await read(made, app);

    expect(app.logic.bookmarks.has.value).toBe(false);
  });

  test("DEVICE-013 another account sees none, and a sign-out forgets them", async () => {
    const made = device();
    const app = await made.open();
    await read(made, app, { page: 41 });

    await app.logic.signOut.signOut();
    await settled();

    expect(made.storage.getItem(`dogear.bookmarks.${bookworm.id}`)).toBeNull();
    expect(made.storage.getItem(`dogear.retellings.${bookworm.id}`)).toBeNull();
    await made.server.signIn({ name: storyteller.name, password: PASSWORD });
    const again = await made.open();
    expect(again.logic.bookmarks.has.value).toBe(false);
  });

  test("DEVICE-013 a stored value that cannot be read is a fault, and the core server is asked", async () => {
    const made = device();
    await read(made, await made.open());
    made.storage.setItem(`dogear.bookmarks.${bookworm.id}`, "not JSON");

    const again = await made.open();

    expect(takeFaults()).toEqual([{ kind: "unreadableStoredValue", value: "bookmarks" }]);
    expect(again.logic.bookmarks.has.value).toBe(true);
  });
});
