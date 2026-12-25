import { describe, expect, test, vi } from "vitest";

import { knownLanguage } from "../mock/language";
import {
  CLOCK_START,
  fakeBookId,
  fakeClock,
  fakeCoreServer,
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
  settled,
} from "../test/fakes";
import { createLogic, type Account, type Book } from ".";

const bookworm: Account = { id: "00000000-0000-4000-8000-00000000000a", name: "bookworm", role: "reader", bookLanguages: [], tier: "navigator" };
const storyteller: Account = { ...bookworm, id: "00000000-0000-4000-8000-00000000000c", name: "storyteller" };
const lighthouse: Book = { id: fakeBookId(1), title: "The Lighthouse Cat", language: knownLanguage("en"), hasCover: false };
const fox: Book = { ...lighthouse, id: fakeBookId(2), title: "The Fox and the Crow" };
const first = fakeUuid(1);
const second = fakeUuid(2);
// Reading sessions that another device started.
const elsewhere = "00000000-0000-4000-8000-0000000000e1";
const elsewhereToo = "00000000-0000-4000-8000-0000000000e2";
const minutes = 60_000;
const laterStop = "2026-03-14T16:10:00.000Z";
const text = "A fox outwits a crow.";

/** The device of bookworm, whose current book is the fox. */
function device() {
  const server = fakeCoreServer([bookworm, storyteller], [lighthouse, fox]);
  server.holdSignIn(bookworm);
  const storage = fakeStorage();
  const photoStore = fakePhotoStore();
  const clock = fakeClock();
  const newId = fakeUuidSource();
  return {
    server,
    clock,
    photoStore,
    open: async (path = "/") => {
      const scheduler = fakeScheduler();
      const history = fakeHistory(path);
      const logic = createLogic({
        api: server,
        covers: fakeCovers,
        photos: fakePhotoScaler(),
        photoStore,
        coverStore: fakeCoverStore(),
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

type Opened = Awaited<ReturnType<ReturnType<typeof device>["open"]>>;

/** Read the current book for twenty minutes and stop. */
async function readAndStop({ logic }: Opened, clock: { advance: (milliseconds: number) => void }): Promise<void> {
  logic.unfinished.open();
  clock.advance(20 * minutes);
  logic.reading.stop();
  await settled();
}

function idsOf({ logic }: Opened): string[] {
  return logic.unfinished.sessions.value.map(({ id }) => id);
}

function kindsOf({ received }: { readonly received: readonly { readonly kind: string }[] }): string[] {
  return received.map(({ kind }) => kind);
}

describe("finishing later", () => {
  test("SCREEN-029 the summary and the photos stay, also after a reload, and going on returns to them", async () => {
    const made = device();
    const app = await made.open();
    await readAndStop(app, made.clock);
    app.logic.scanning.add(pagePhoto());
    await settled();
    app.logic.reading.markScanned(true);
    app.logic.reading.changeDraft(text);

    app.logic.view.finishLater();
    await settled();
    expect(app.logic.view.screen.value).toBe("books");

    const again = await made.open();
    expect(again.logic.view.screen.value).toBe("books");
    expect(again.logic.unfinished.action.value.label).toBe("goOnReading");
    expect(again.logic.unfinished.sessions.value).toMatchObject([{ id: first, text, isElsewhere: false }]);

    again.logic.unfinished.open();
    expect(again.logic.view.screen.value).toBe("unfinished");
    again.logic.unfinished.goOn(first);
    expect(again.logic.view.screen.value).toBe("summary");
    expect(again.logic.view.draft.value).toBe(text);
    expect(again.logic.scanning.photos.value).toHaveLength(1);
    await again.history.moved();
    again.logic.view.finishLater();
    expect(again.logic.view.screen.value).toBe("books");
  });

  test("SCREEN-029 the reader can read another book meanwhile, and its cover keeps the mark", async () => {
    const made = device();
    const app = await made.open();
    await readAndStop(app, made.clock);
    app.logic.view.finishLater();

    app.logic.books.choose(lighthouse.id);
    expect(app.logic.unfinished.action.value.label).toBe("startReading");
    expect([...app.logic.unfinished.bookIds.value]).toEqual([fox.id]);
    app.logic.unfinished.open();
    expect(app.logic.view.screen.value).toBe("reading");
  });

  test("SCREEN-029 a reading session whose summary was refused is offered like any other", async () => {
    const made = device();
    const app = await made.open();
    await readAndStop(app, made.clock);
    app.logic.reading.markScanned(true);
    app.logic.reading.changeDraft(text);
    made.server.rejectNext("summary", "summary_too_long");
    app.logic.reading.submit();
    await settled();
    expect(app.logic.view.screen.value).toBe("summary");

    app.logic.view.finishLater();
    await settled();

    expect(app.logic.unfinished.action.value.label).toBe("goOnReading");
    expect(app.logic.unsaved.sessions.value).toEqual([]);
    app.logic.unfinished.open();
    app.logic.unfinished.goOn(first);
    expect(app.logic.view.screen.value).toBe("summary");
    expect(app.logic.view.draft.value).toBe(text);
    app.logic.reading.submit();
    await settled();
    expect(await made.server.getReadingSession(first)).toMatchObject({ data: { state: "completed" } });
  });
});

describe("the unfinished reading sessions of a book", () => {
  test("SCREEN-030 on the path of the screen, choosing another book opens no other screen", async () => {
    const made = device();
    const app = await made.open();
    await readAndStop(app, made.clock);
    app.logic.view.finishLater();
    app.logic.books.choose(lighthouse.id);
    await settled();
    made.server.goDown();

    const offline = await made.open("/books/unfinished");
    expect(offline.logic.view.screen.value).toBe("books");
    offline.logic.books.choose(fox.id);
    await offline.history.moved();

    expect(offline.logic.view.screen.value).toBe("books");
    expect(offline.logic.navigation.route.value).toBe("books");
    expect(offline.logic.unfinished.action.value.label).toBe("goOnReading");
  });

  test("SCREEN-030 a list that does not come is no error of the reader", async () => {
    const made = device();
    vi.spyOn(made.server, "listUnfinishedReadingSessions").mockResolvedValue({ kind: "unreachable" });
    const app = await made.open();
    await readAndStop(app, made.clock);
    app.logic.view.finishLater();
    await settled();

    expect(idsOf(app)).toEqual([first]);
    expect(app.logic.view.unsentNotice.value).toBeNull();
    expect(app.logic.reading.rejections.value).toEqual([]);
    expect(app.logic.unsaved.sessions.value).toEqual([]);
  });

  test("SCREEN-030 one of another device is offered, running or stopped, and the reader goes on with it", async () => {
    const made = device();
    await made.server.startReadingSession(elsewhereToo, { bookId: fox.id, startedAt: laterStop });
    await made.server.startReadingSession(elsewhere, { bookId: fox.id, startedAt: CLOCK_START });
    await made.server.stopReading(elsewhere, { stoppedAt: laterStop });
    const app = await made.open();

    expect(app.logic.unfinished.sessions.value).toMatchObject([
      { id: elsewhere, isElsewhere: true, text: "", readFor: { values: { time: "10 minutes" } } },
      { id: elsewhereToo, isElsewhere: true, readFor: { message: "unfinishedRunning" } },
    ]);
    app.logic.unfinished.open();
    app.logic.unfinished.goOn(elsewhere);
    expect(app.logic.view.screen.value).toBe("scan");
    app.logic.reading.markScanned(true);
    app.logic.reading.changeDraft(text);
    app.logic.reading.submit();
    await settled();
    expect(made.server.received.at(-1)).toMatchObject({ kind: "summary", readingSessionId: elsewhere });
    app.logic.view.showBooks();
    await settled();
    expect(idsOf(app)).toEqual([elsewhereToo]);

    app.logic.unfinished.open();
    app.logic.unfinished.goOn(elsewhereToo);
    expect(app.logic.view.screen.value).toBe("reading");
  });

  test("SCREEN-030 a new one replaces them only after the question", async () => {
    const made = device();
    await made.server.startReadingSession(elsewhere, { bookId: fox.id, startedAt: CLOCK_START });
    await made.server.startReadingSession(elsewhereToo, { bookId: lighthouse.id, startedAt: CLOCK_START });
    const app = await made.open();
    app.logic.books.choose(fox.id);
    app.logic.unfinished.open();
    app.logic.unfinished.goOn(elsewhere);
    app.logic.reading.stop();
    app.logic.view.finishLater();
    await settled();
    app.logic.unfinished.open();

    app.logic.unfinished.startAgain();
    expect(app.logic.view.screen.value).toBe("unfinished");
    app.logic.unfinished.ask();
    app.logic.unfinished.cancel();
    app.logic.unfinished.startAgain();
    expect(app.logic.view.screen.value).toBe("unfinished");

    app.logic.unfinished.ask();
    app.logic.unfinished.startAgain();
    expect(app.logic.view.screen.value).toBe("reading");
    await settled();
    expect(await made.server.listUnfinishedReadingSessions()).toMatchObject({
      data: [{ id: elsewhereToo }, { id: first }],
    });
  });

  test("SCREEN-030 the warning tells how many a new one deletes", async () => {
    const made = device();
    await made.server.startReadingSession(elsewhere, { bookId: fox.id, startedAt: CLOCK_START });
    const app = await made.open();
    expect(app.logic.unfinished.question.value.message).toBe("startAgainQuestion");

    await made.server.startReadingSession(elsewhereToo, { bookId: fox.id, startedAt: CLOCK_START });
    await app.logic.wake();
    expect(app.logic.unfinished.question.value).toEqual({ message: "startAgainQuestionMany", values: { count: "2" } });

    app.logic.unfinished.open();
    app.logic.unfinished.ask();
    app.logic.unfinished.startAgain();
    await settled();
    expect(kindsOf(made.server).slice(-3)).toEqual(["discard", "discard", "start"]);
  });

  test("DEVICE-004 SCREEN-030 those of another account never show", async () => {
    const made = device();
    const app = await made.open();
    await readAndStop(app, made.clock);
    app.logic.view.finishLater();
    await settled();

    made.server.holdSignIn(storyteller);
    const other = await made.open();

    expect(idsOf(other)).toEqual([]);
    expect(other.logic.unfinished.bookIds.value.size).toBe(0);
  });

  test("SCREEN-030 the path of the screen shows it, and shows the books where there is none", async () => {
    const made = device();
    const none = await made.open("/books/unfinished");
    await none.history.moved();
    expect(none.logic.view.screen.value).toBe("books");
    expect(none.logic.navigation.route.value).toBe("books");

    await made.server.startReadingSession(elsewhere, { bookId: fox.id, startedAt: CLOCK_START });
    const one = await made.open("/books/unfinished");
    expect(one.logic.view.screen.value).toBe("unfinished");
    one.logic.navigation.back();
    await one.history.moved();
    expect(one.logic.view.screen.value).toBe("books");
  });

  test("SCREEN-030 without the core server those of the device show, and another book can be started", async () => {
    const made = device();
    const app = await made.open();
    await readAndStop(app, made.clock);
    app.logic.view.finishLater();
    made.server.goDown();

    const again = await made.open();
    expect(idsOf(again)).toEqual([first]);
    again.logic.books.choose(lighthouse.id);
    again.logic.unfinished.open();
    expect(again.logic.view.screen.value).toBe("reading");
  });
});

describe("a discarded reading session", () => {
  test("DEVICE-011 is told once the core server answers, never shows meanwhile and holds back no other", async () => {
    const made = device();
    const app = await made.open();
    await readAndStop(app, made.clock);
    app.logic.view.finishLater();
    await settled();
    made.server.goDown();
    app.logic.unfinished.open();
    app.logic.unfinished.ask();
    app.logic.unfinished.startAgain();
    await settled();

    const again = await made.open();
    expect(again.logic.view.screen.value).toBe("reading");
    expect(again.logic.reading.sessions.value.map(({ id }) => id)).toEqual([second]);
    made.server.comeUp();
    await again.logic.wake();

    expect(kindsOf(made.server)).toEqual(["start", "stop", "discard", "start"]);
    expect(await made.server.getReadingSession(first)).toMatchObject({ code: "reading_session_unknown" });
  });

  test("DEVICE-011 does not return with a list that was asked for before", async () => {
    const made = device();
    const app = await made.open();
    await readAndStop(app, made.clock);
    app.logic.view.finishLater();
    await settled();
    app.logic.unfinished.open();
    app.logic.unfinished.ask();
    app.logic.unfinished.startAgain();
    app.logic.reading.stop();
    app.logic.reading.markScanned(true);
    app.logic.view.finishLater();
    await settled();

    expect(idsOf(app)).toEqual([second]);
  });

  test("DEVICE-011 stays away while no newer list comes", async () => {
    const made = device();
    await made.server.startReadingSession(elsewhere, { bookId: fox.id, startedAt: CLOCK_START });
    const app = await made.open();
    app.logic.unfinished.open();
    app.logic.unfinished.ask();
    app.logic.unfinished.startAgain();
    await settled();
    expect(app.logic.reading.discards.value).toEqual([]);
    made.server.goDown();
    app.logic.reading.stop();
    app.logic.view.finishLater();
    await settled();

    expect(idsOf(app)).toEqual([first]);
  });

  test("DEVICE-011 is gone from another tab as well", async () => {
    const made = device();
    const tab = await made.open();
    await readAndStop(tab, made.clock);
    tab.logic.view.finishLater();
    await settled();
    const other = await made.open();
    other.logic.unfinished.open();
    expect(idsOf(other)).toEqual([first]);

    tab.logic.unfinished.ask();
    tab.logic.unfinished.startAgain();
    await settled();
    await other.logic.storageChanged(`dogear.reading.${bookworm.id}`);
    await settled();

    expect(idsOf(other)).toEqual([second]);
    expect(kindsOf(made.server)).toEqual(["start", "stop", "discard", "start"]);
  });

  test("DEVICE-011 one whose start was never sent does not reach the core server", async () => {
    const made = device();
    const app = await made.open();
    made.server.goDown();
    await readAndStop(app, made.clock);
    app.logic.view.finishLater();
    app.logic.unfinished.open();
    app.logic.unfinished.ask();
    app.logic.unfinished.startAgain();
    await settled();
    made.server.comeUp();
    await app.logic.wake();
    await settled();

    expect(kindsOf(made.server)).toEqual(["discard", "start"]);
    expect(await made.server.listUnfinishedReadingSessions()).toMatchObject({ data: [{ id: second }] });
  });

  test("DEVICE-011 a discard that waits is not told as reading that is safe", async () => {
    const made = device();
    await made.server.startReadingSession(elsewhere, { bookId: fox.id, startedAt: CLOCK_START });
    const app = await made.open();
    made.server.rejectNext("start", "request_malformed");
    app.logic.unfinished.ask();
    made.server.failNext("discard");
    app.logic.unfinished.startAgain();
    await settled();

    expect(app.logic.reading.discards.value).toEqual([elsewhere]);
    expect(app.logic.view.unsentNotice.value).toBeNull();
  });
});

describe("a reading session that ended on another device", () => {
  /** A device that holds a reading session for later, which the core server knows. */
  async function withOneForLater(draft = "") {
    const made = device();
    const app = await made.open();
    await readAndStop(app, made.clock);
    app.logic.reading.changeDraft(draft);
    app.logic.view.finishLater();
    await settled();
    return { ...made, app };
  }

  /** The network returns, and all that follows from the answers is sent. */
  async function ask({ logic, scheduler }: Opened): Promise<void> {
    await logic.wake();
    await settled();
    scheduler.runNext();
    await settled();
  }

  test("DEVICE-012 one that was discarded is forgotten without a word", async () => {
    const { server, app } = await withOneForLater();
    await server.discardReadingSession(first);

    await ask(app);

    expect(app.logic.reading.sessions.value).toEqual([]);
    expect(app.logic.reading.rejections.value).toEqual([]);
    expect(app.logic.unsaved.sessions.value).toEqual([]);
    expect(app.logic.unfinished.action.value.label).toBe("startReading");
    expect(app.logic.reading.endedNotice.value).toBeNull();
  });

  test.each(["discarded", "handed in"] as const)(
    "DEVICE-012 the reader who is reading in one that was %s learns that it ended, until they go on",
    async (how) => {
      const made = device();
      await made.server.startReadingSession(elsewhere, { bookId: fox.id, startedAt: CLOCK_START });
      const app = await made.open();
      app.logic.unfinished.open();
      app.logic.unfinished.goOn(elsewhere);
      if (how === "discarded") {
        await made.server.discardReadingSession(elsewhere);
      } else {
        await made.server.stopReading(elsewhere, { stoppedAt: laterStop });
        await made.server.submitSummary(elsewhere, { text: "A crow.", writtenAt: laterStop });
      }
      made.clock.advance(30 * minutes);
      expect(app.logic.reading.endedNotice.value).toBeNull();

      app.logic.reading.stop();
      await ask(app);

      expect(app.logic.view.screen.value).toBe("books");
      expect(app.logic.reading.endedNotice.value).toBe("endedElsewhere");
      app.logic.unfinished.open();
      // A book whose reading session was handed in opens at its bookmark.
      if (how === "handed in") {
        app.logic.bookmarks.start();
      }
      expect(app.logic.view.screen.value).toBe("reading");
      expect(app.logic.reading.endedNotice.value).toBeNull();
    },
  );

  test("DEVICE-012 DEVICE-007 one with a text here is kept until the reader discards it", async () => {
    const { server, app } = await withOneForLater(text);
    await server.discardReadingSession(first);

    await ask(app);

    expect(idsOf(app)).toEqual([]);
    expect(app.logic.unsaved.sessions.value).toMatchObject([
      { id: first, summary: text, reason: "rejectionReadingSessionDiscarded", refused: true, canTryAgain: false },
    ]);
    app.logic.unsaved.ask(first);
    app.logic.unsaved.discard();
    await settled();
    expect(app.logic.reading.sessions.value).toEqual([]);
  });

  test("DEVICE-012 one that was handed in is forgotten, and one with a text here is kept", async () => {
    for (const [draft, kept] of [["", []], [text, [first]]] as const) {
      const { server, app } = await withOneForLater(draft);
      await server.submitSummary(first, { text: "A crow.", writtenAt: "2026-03-14T17:00:00.000Z" });

      await app.logic.wake();
      await settled();

      expect(app.logic.unsaved.sessions.value.map(({ id }) => id)).toEqual(kept);
      expect(app.logic.reading.sessions.value.map(({ id }) => id)).toEqual(kept);
      expect(idsOf(app)).toEqual([]);
    }
  });

  test("DEVICE-012 an answer that crosses the summary changes nothing", async () => {
    const { server, app } = await withOneForLater(text);
    type Recorded = Awaited<ReturnType<typeof server.getReadingSession>>;
    let answer: (recorded: Recorded) => void = () => undefined;
    const late = new Promise<Recorded>((resolve) => {
      answer = resolve;
    });
    const asks = vi.spyOn(server, "getReadingSession").mockImplementationOnce(async () => late);
    vi.spyOn(server, "listUnfinishedReadingSessions").mockResolvedValue({ kind: "confirmed", data: [] });
    void app.logic.wake();
    await settled();
    expect(asks).toHaveBeenCalledOnce();
    app.logic.unfinished.open();
    app.logic.unfinished.goOn(first);
    app.logic.reading.markScanned(true);
    app.logic.reading.submit();
    await settled();

    answer({ kind: "rejected", code: "reading_session_unknown" });
    await settled();
    // What is sent again waits for a timer.
    app.scheduler.runNext();
    await settled();

    expect(kindsOf(server)).toEqual(["start", "stop", "summary"]);
  });

  test("DEVICE-012 one with a write under way is not asked for", async () => {
    const made = device();
    const app = await made.open();
    app.logic.unfinished.open();
    await settled();
    made.server.failNext("stop");
    app.logic.reading.stop();
    await settled();
    const asks = vi.spyOn(made.server, "getReadingSession");
    vi.spyOn(made.server, "listUnfinishedReadingSessions").mockResolvedValue({ kind: "confirmed", data: [] });

    app.logic.view.finishLater();
    await settled();

    expect(idsOf(app)).toEqual([first]);
    expect(asks).not.toHaveBeenCalled();
  });

  test("DEVICE-006 a stop that the core server lost is sent again", async () => {
    const { server, app } = await withOneForLater();
    server.loseStop(first);

    await ask(app);

    expect(kindsOf(server)).toEqual(["start", "stop", "stop"]);
    expect(idsOf(app)).toEqual([first]);
  });

  test("DEVICE-012 one that was handed in, with a photo that was not sent, is kept until the photo is", async () => {
    const made = device();
    const app = await made.open();
    await readAndStop(app, made.clock);
    made.server.goDown();
    app.logic.scanning.add(pagePhoto());
    await settled();
    app.logic.view.finishLater();
    made.server.comeUp();
    await made.server.submitSummary(first, { text: "A crow.", writtenAt: "2026-03-14T17:00:00.000Z" });

    await ask(app);

    // The attempt that failed, and its repeat.
    expect(made.server.scans).toHaveLength(2);
    expect(app.logic.reading.sessions.value).toEqual([]);
    expect(app.logic.unsaved.sessions.value).toEqual([]);
  });

  test("DEVICE-012 one with a photo that was not sent is kept", async () => {
    const made = device();
    const app = await made.open();
    await readAndStop(app, made.clock);
    made.server.goDown();
    app.logic.scanning.add(pagePhoto());
    await settled();
    app.logic.view.finishLater();
    made.server.comeUp();
    await made.server.discardReadingSession(first);

    await ask(app);

    expect(app.logic.unsaved.sessions.value).toMatchObject([{ id: first, canTryAgain: false }]);
    expect(made.photoStore.records.size).toBe(1);
  });

  test("DEVICE-006 one that the core server lost is sent again and stays", async () => {
    const { server, app } = await withOneForLater(text);
    server.loseReadingSession(first);

    await ask(app);

    expect(idsOf(app)).toEqual([first]);
    expect(await server.getReadingSession(first)).toMatchObject({ data: { state: "awaiting_summary" } });
  });
});
