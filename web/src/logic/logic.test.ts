import { describe, expect, test, vi } from "vitest";

import {
  CLOCK_START,
  fakeClock,
  fakeCoreServer,
  fakeCoverPixels, fakeCovers, fakeCoverStore, fakePhotoScaler, fakePhotoStore,
  fakeHistory,
  fakeScheduler,
  fakeStorage,
  fakeUuidSource,
  PASSWORD,
  fakeBookId,
  fakeUuid,
  pagePhoto,
  settled,
  type FakeClock,
  type FakeCoverStore,
  type FakeHistory,
  type FakePhotoStore,
  type FakeCoreServer,
  type FakeScheduler,
  type FakeStorage,
} from "../test/fakes";
import { locale } from "../messages";
import { takeFaults } from "./faults";
import { createLogic, type Account, type Book, type KeyValueStorage, type Logic } from ".";
import { knownLanguage } from "../mock/language";

const bookworm: Account = { id: "00000000-0000-4000-8000-00000000000a", name: "bookworm", role: "reader", bookLanguages: [], tier: "navigator", goals: ["comprehension"] };
const storyteller: Account = {
  id: "00000000-0000-4000-8000-00000000000c",
  name: "storyteller",
  role: "reader",
  bookLanguages: [],
  tier: "navigator",
  goals: ["comprehension"],
};
const asBookworm = { name: bookworm.name, password: PASSWORD };
const asStoryteller = { name: storyteller.name, password: PASSWORD };
const bookId = "00000000-0000-4000-8000-00000000000b";
const fox = { id: bookId, title: "The Fox and the Crow", language: knownLanguage("en"), pageCount: 48, hasCover: false };
const recordKey = `dogear.reading.v2.${bookworm.id}`;
/** The key under which an earlier build of the app stored its record. */
const earlierKey = `dogear.reading.${bookworm.id}`;
const first = fakeUuid(1);
const second = fakeUuid(2);
const minutes = 60_000;
// The score of a reading session without a photo: twenty minutes and a summary.
const withoutPhotos = { message: "scoreMany", values: { count: "55" } };
const afterTwentyMinutes = "2026-03-14T16:20:00.000Z";
const afterTwentyFiveMinutes = "2026-03-14T16:25:00.000Z";

interface OpenApp {
  readonly logic: Logic;
  readonly scheduler: FakeScheduler;
  /** The history of the browser in this tab. */
  readonly history: FakeHistory;
}

interface Device {
  readonly server: FakeCoreServer;
  readonly storage: FakeStorage;
  readonly clock: FakeClock;
  readonly coverStore: FakeCoverStore;
  /** Open the browser app on the device: a first visit, a reload after a crash, or a second tab. */
  readonly open: (tabStorage?: KeyValueStorage, photoStore?: FakePhotoStore, api?: FakeCoreServer) => OpenApp;
}

function device(books: readonly Book[] = [fox]): Device {
  const server = fakeCoreServer([bookworm, storyteller], books);
  const storage = fakeStorage();
  const clock = fakeClock();
  const newId = fakeUuidSource();
  const coverStore = fakeCoverStore();
  return {
    server,
    storage,
    clock,
    coverStore,
    open: (tabStorage = storage, photoStore = fakePhotoStore(), api = server) => {
      const scheduler = fakeScheduler();
      const history = fakeHistory("/");
      const logic = createLogic({
        api,
        covers: fakeCovers,
        photos: fakePhotoScaler(),
        photoStore,
        coverStore,
        coverPixels: fakeCoverPixels(),
        storage: tabStorage,
        history,
        clock,
        scheduler,
        newId,
        bookLanguage: knownLanguage("en"),
        reload: () => undefined,
      });
      history.onMove(logic.navigation.follow);
      return { logic, scheduler, history };
    },
  };
}

/** A device on which bookworm has signed in. */
async function deviceOfBookworm(books?: readonly Book[]): Promise<Device & OpenApp> {
  const made = device(books);
  const app = made.open();
  await app.logic.signIn.signIn(asBookworm);
  return { ...made, ...app };
}

/** Read for twenty minutes, then write a summary for five. */
function readAndSummarize(logic: Logic, clock: FakeClock, summary: string): void {
  logic.reading.start(bookId);
  clock.advance(20 * minutes);
  logic.reading.stop();
  clock.advance(5 * minutes);
  logic.reading.changeDraft(summary);
  logic.reading.submit();
}

/** As `readAndSummarize`, with a photo of a page, so that there is something to ask about. */
async function readPageAndSummarize(logic: Logic, clock: FakeClock, summary: string): Promise<void> {
  logic.reading.start(bookId);
  clock.advance(20 * minutes);
  logic.reading.stop();
  logic.scanning.add(pagePhoto());
  await settled();
  clock.advance(5 * minutes);
  logic.reading.markScanned(true);
  logic.reading.changeDraft(summary);
  logic.reading.submit();
}

/** The storage of the device as one tab sees it. While `refusing` holds, it refuses the writes of this tab only. */
function tabStorage(storage: FakeStorage): KeyValueStorage & { refusing: boolean } {
  return {
    refusing: false,
    getItem: (key) => storage.getItem(key),
    setItem(key, value) {
      if (this.refusing) {
        throw new Error("The storage is full.");
      }
      storage.setItem(key, value);
    },
    removeItem: (key) => {
      storage.removeItem(key);
    },
  };
}

function received(server: FakeCoreServer): string[] {
  return server.received.map((write) => `${write.account} ${write.kind} ${write.readingSessionId}`);
}

describe("the app opened during an outage", () => {
  const hare: Book = { id: fakeBookId(2), title: "The Hare and the Tortoise", language: knownLanguage("en"), hasCover: true };

  /** The app opened again on a device that bookworm used, while the core server is down. */
  async function openedInOutage(books: readonly Book[] = [fox, hare]): Promise<Device & OpenApp> {
    const made = await deviceOfBookworm(books);
    await settled();
    made.server.goDown();
    const app = made.open();
    return { ...made, ...app };
  }

  test("DEVICE-010 SCREEN-028 the books show at once, in their order, and say so when the core server is out of reach", async () => {
    const { logic } = await openedInOutage();
    expect(logic.view.screen.value).toBe("books");
    expect(logic.books.list.value).toEqual([fox, hare]);
    expect(logic.view.booksNotice.value).toBeNull();

    await logic.wake();

    expect(logic.view.screen.value).toBe("books");
    expect(logic.books.current.value).toEqual(hare);
    expect(logic.view.booksNotice.value).toBe("booksOffline");
  });

  test("SCREEN-028 the notice goes when the core server returns, and the list is that of the core server", async () => {
    const { server, logic } = await openedInOutage();
    await logic.wake();
    server.loseBooks();
    server.comeUp();

    await logic.wake();
    await settled();

    expect(logic.view.booksNotice.value).toBeNull();
    expect(logic.books.list.value).toEqual([]);
    expect(logic.books.empty.value).toBe(true);
  });

  test("SCREEN-028 the notice about unsaved work stands alone", async () => {
    const { logic, clock } = await openedInOutage();
    await logic.wake();
    readAndSummarize(logic, clock, "A fox outwits a crow.");
    logic.view.showBooks();

    expect(logic.view.screen.value).toBe("books");
    expect(logic.view.unsentNotice.value).toBe("unsentUnreachable");
    expect(logic.view.booksNotice.value).toBeNull();
  });

  test("SCREEN-002 DEVICE-010 a reading session that starts in the outage is recorded when the core server returns", async () => {
    const { server, clock, logic, open } = await openedInOutage();
    await logic.wake();
    readAndSummarize(logic, clock, "A fox outwits a crow.");
    const reopened = open().logic;
    expect(reopened.view.screen.value).toBe("submitted");
    expect(received(server)).toEqual([]);
    server.comeUp();

    await reopened.wake();
    await settled();

    expect(received(server)).toEqual([`bookworm start ${first}`, `bookworm stop ${first}`, `bookworm summary ${first}`]);
  });

  test("DEVICE-004 a reading session of the last account waits for its own sign-in", async () => {
    const { server, logic } = await openedInOutage();
    logic.reading.start(bookId);
    server.endSignIn();
    server.comeUp();
    await logic.wake();
    expect(logic.view.screen.value).toBe("signIn");

    await logic.signIn.signIn(asStoryteller);
    await settled();
    expect(logic.view.screen.value).toBe("books");
    expect(received(server)).toEqual([]);
    await logic.signIn.signOut();

    await logic.signIn.signIn(asBookworm);
    await settled();
    expect(logic.view.screen.value).toBe("reading");
    expect(received(server)).toEqual([`bookworm start ${first}`]);
  });

  test("DEVICE-010 a book that was added is on the device too", async () => {
    const { server, logic, open } = await deviceOfBookworm();
    await settled();
    logic.books.form.changeTitle("The Owl and the Pussycat");
    await logic.books.form.submit();
    server.goDown();

    expect(open().logic.books.list.value.map(({ title }) => title)).toEqual([fox.title, "The Owl and the Pussycat"]);
  });

  test.each([
    ["a sign-out", async (app: Device & OpenApp) => app.logic.signIn.signOut()],
    [
      "a sign-in that ended",
      async (app: Device & OpenApp) => {
        app.server.endSignIn();
        await app.logic.wake();
        await app.logic.signIn.check();
      },
    ],
  ] as const)("DEVICE-010 %s takes the books and the covers off the device", async (_name, end) => {
    const app = await deviceOfBookworm([fox, hare]);
    await settled();
    expect([...app.coverStore.covers.keys()]).toEqual([hare.id]);

    await end(app);
    await settled();

    expect(app.logic.view.screen.value).toBe("signIn");
    expect(app.storage.getItem(`dogear.books.${bookworm.id}`)).toBeNull();
    expect(app.coverStore.covers.size).toBe(0);
  });

  test("DEVICE-010 a book whose answer comes after the sign-out puts nothing back on the device", async () => {
    const { server, storage, logic } = await deviceOfBookworm();
    await settled();
    const requests = { addBook: server.addBook };
    let answer = (): void => undefined;
    vi.spyOn(server, "addBook").mockImplementation(async (book) => {
      const added = await requests.addBook(book);
      await new Promise<void>((resolve) => {
        answer = resolve;
      });
      return added;
    });
    logic.books.form.changeTitle("The Owl and the Pussycat");
    const adding = logic.books.form.submit();
    await settled();
    await logic.signIn.signOut();

    answer();
    await adding;

    expect(logic.view.screen.value).toBe("signIn");
    expect(storage.getItem(`dogear.books.${bookworm.id}`)).toBeNull();
  });

  test("SCREEN-028 before the sign-in is confirmed each screen sends nothing but the check of the sign-in", async () => {
    const { server, storage, open } = await openedInOutage();
    // Only a parent has the household screen.
    storage.setItem("dogear.account", JSON.stringify({ ...bookworm, role: "parent" }));
    // The screens of a reader are of the reader that was chosen.
    storage.setItem(`dogear.chosenReader.${bookworm.id}`, JSON.stringify({ readerId: fakeBookId(9) }));
    const sent: string[] = [];
    const proxied = new Proxy(server, {
      get: (target, name) => {
        const operation = Reflect.get(target, name) as (...input: unknown[]) => unknown;
        return (...input: unknown[]) => {
          sent.push(String(name));
          return operation(...input);
        };
      },
    });
    const { logic } = open(undefined, undefined, proxied);
    await logic.wake();

    const routes = ["findBook", "checkBook", "account", "household", "householdReader", "readerSettings", "books"] as const;
    for (const route of routes) {
      logic.navigation.open(route);
      await logic.wake();
      await settled();
      expect(logic.view.screen.value).toBe(route);
    }

    expect(new Set(sent)).toEqual(new Set(["getAccount"]));
  });

  test("SCREEN-028 DEVICE-010 before the sign-in is confirmed only a cover that the device holds is shown", async () => {
    const owl: Book = { ...hare, id: fakeBookId(3), title: "The Owl and the Pussycat" };
    const { server, coverStore, open } = await openedInOutage([hare, owl]);
    await coverStore.remove(owl.id);
    const { logic } = open();
    await settled();
    expect(logic.books.coverOf(hare.id)).toBe(fakeCovers.ofBook(hare.id));
    expect(logic.books.coverOf(owl.id)).toBeNull();

    server.comeUp();
    await logic.wake();

    expect(logic.books.coverOf(owl.id)).toBe(fakeCovers.ofBook(owl.id));
  });

  test("SCREEN-028 an empty list on the device does not claim that there are no books", async () => {
    const { logic } = await openedInOutage([]);
    await logic.wake();

    expect(logic.books.empty.value).toBe(false);
    expect(logic.view.booksNotice.value).toBe("booksUnreachable");
  });

  test("DEVICE-007 a reading session of a book that the core server no longer has waits on the device", async () => {
    const { server, clock, logic } = await openedInOutage();
    await logic.wake();
    readAndSummarize(logic, clock, "A fox outwits a crow.");
    server.loseBooks();
    server.comeUp();

    await logic.wake();
    await settled();

    expect(logic.unsaved.sessions.value).toMatchObject([{ id: first }]);
  });

  test("SCREEN-028 a device that lost its list says that it cannot get the books, not that there are none", async () => {
    const { storage, open } = await openedInOutage();
    storage.removeItem(`dogear.books.${bookworm.id}`);
    const { logic } = open();
    expect(logic.view.booksNotice.value).toBe("booksLoading");

    await logic.wake();

    expect(logic.books.empty.value).toBe(false);
    expect(logic.view.booksNotice.value).toBe("booksUnreachable");
  });

  test("FAULT-001 DEVICE-010 a storage that refuses leaves the books of the core server on the screen", async () => {
    const { server, storage, open } = device();
    server.holdSignIn(bookworm);
    storage.refuseWrites();
    const { logic } = open();
    await logic.wake();
    await settled();

    expect(logic.books.list.value).toEqual([fox]);
    expect(takeFaults()).toEqual([{ kind: "storageRefused", action: "write", error: "Error" }]);
  });

  test("SCREEN-028 before the sign-in is confirmed the forms keep what is typed, send nothing and say why", async () => {
    const { server, logic } = await openedInOutage();
    await logic.wake();
    logic.navigation.open("findBook");
    logic.books.search.changeText("The Owl");
    await logic.books.search.find();
    expect(logic.books.search.failure.value).toBe("tryAgainLater");
    expect(logic.books.search.text.value).toBe("The Owl");
    logic.navigation.open("checkBook");
    logic.books.form.changeTitle("The Owl and the Pussycat");
    await logic.books.form.submit();

    expect(logic.view.screen.value).toBe("checkBook");
    expect(logic.books.form.failure.value).toBe("tryAgainLater");
    expect(logic.books.form.title.value).toBe("The Owl and the Pussycat");
    expect(server.searches).toEqual([]);
  });

  test("SCREEN-028 the last account is named, and signing out says that it did not work", async () => {
    const { logic } = await openedInOutage();
    await logic.wake();
    expect(logic.signOut.accountInitial.value).toBe("B");

    await logic.signOut.signOut();

    expect(logic.signOut.failure.value).toBe("signOutFailed");
    expect(logic.view.screen.value).toBe("books");
  });
});

describe("the reading session on the device", () => {
  test("DEVICE-001 a reading session survives a restart of the browser app", async () => {
    const { server, logic, open } = await deviceOfBookworm();
    server.goDown();
    logic.reading.start(bookId);

    const restarted = open().logic;

    expect(restarted.reading.session.value).toEqual({
      kind: "reading",
      id: first,
      bookId,
      startedAt: CLOCK_START,
    });
  });

  test("DEVICE-001 the stop and every change of the summary draft survive a restart", async () => {
    const { server, clock, logic, open } = await deviceOfBookworm();
    server.goDown();
    logic.reading.start(bookId);
    clock.advance(20 * minutes);
    logic.reading.stop();
    logic.reading.changeDraft("A fox");
    logic.reading.changeDraft("A fox outwits");

    const restarted = open().logic;

    expect(restarted.reading.session.value).toEqual({
      kind: "awaitingSummary",
      id: first,
      bookId,
      startedAt: CLOCK_START,
      stoppedAt: afterTwentyMinutes,
      draft: "A fox outwits",
      scanned: false,
    });
  });

  test("DEVICE-001 a submitted summary survives a restart until the core server confirms it", async () => {
    const { server, clock, logic, open } = await deviceOfBookworm();
    server.goDown();
    readAndSummarize(logic, clock, "A fox outwits a crow.");

    const restarted = open().logic;

    expect(restarted.reading.session.value).toMatchObject({
      kind: "submitted",
      summary: "A fox outwits a crow.",
    });
    expect(restarted.reading.pendingWrites.value.at(-1)).toEqual({
      kind: "summary",
      readingSessionId: first,
      text: "A fox outwits a crow.",
      writtenAt: afterTwentyFiveMinutes,
    });
  });

  test.each([
    ["is no JSON", '{"readingSession": '],
    ["has a later version", JSON.stringify({ version: 2, accountId: bookworm.id, sessions: [] })],
  ])("FAULT-001 a stored record that %s is absent and a fault, and its text is kept", async (_name, text) => {
    const { storage, open } = device();
    storage.setItem(recordKey, text);
    const { logic } = open();

    await logic.signIn.signIn(asBookworm);
    expect(logic.reading.session.value).toEqual({ kind: "none" });
    expect(logic.reading.canStart.value).toBe(true);

    logic.reading.start(bookId);
    expect(storage.getItem(recordKey)).not.toBe(text);
    expect(storage.getItem(`${recordKey}.unreadable`)).toBe(text);
    expect(takeFaults()).toEqual([{ kind: "unreadableStoredValue", value: "readingSession" }]);
  });

  test("a stored rejection that cannot be read is dropped, and the write is sent again", async () => {
    const { server, storage, clock, logic, open } = await deviceOfBookworm();
    logic.reading.start(bookId);
    clock.advance(20 * minutes);
    server.rejectNext("stop", "request_malformed");
    logic.reading.stop();
    await logic.reading.flush();
    expect(logic.reading.rejections.value).toHaveLength(1);
    server.goDown();
    logic.reading.changeDraft("A fox outwits a crow.");
    logic.reading.submit();
    storage.setItem(recordKey, (storage.getItem(recordKey) ?? "").replace("request_malformed", "teapot"));

    const restarted = open().logic;

    expect(restarted.reading.session.value).toMatchObject({
      kind: "submitted",
      summary: "A fox outwits a crow.",
    });
    expect(restarted.reading.pendingWrites.value).toEqual([
      { kind: "stop", readingSessionId: first, stoppedAt: afterTwentyMinutes },
      {
        kind: "summary",
        readingSessionId: first,
        text: "A fox outwits a crow.",
        writtenAt: afterTwentyMinutes,
      },
    ]);
    expect(restarted.reading.rejections.value).toEqual([]);
  });

  test("a change is stored before it is shown", async () => {
    const { storage, logic } = await deviceOfBookworm();
    const storedWhenShown: boolean[] = [];
    logic.reading.session.subscribe((session) => {
      const stored = storage.getItem(recordKey) ?? "";
      storedWhenShown.push(session.kind === "reading" && stored.includes(`"id":"${session.id}"`));
    });

    logic.reading.start(bookId);

    expect(storedWhenShown.at(-1)).toBe(true);
  });

  test("a storage that starts to refuse writes does not undo what the reader did since", async () => {
    const { storage, clock, logic } = await deviceOfBookworm();
    logic.reading.start(bookId);
    storage.refuseWrites();

    clock.advance(20 * minutes);
    logic.reading.stop();
    logic.reading.changeDraft("A fox outwits a crow.");

    expect(logic.reading.session.value).toMatchObject({
      kind: "awaitingSummary",
      stoppedAt: afterTwentyMinutes,
      draft: "A fox outwits a crow.",
    });
    // The answers to the writes change the record too.
    await logic.reading.flush();
    expect(takeFaults()).toEqual([{ kind: "storageRefused", action: "write", error: "Error" }]);
  });

  test("FAULT-001 a storage that refuses writes is a fault and does not stop a reading session", async () => {
    const { server, storage, logic } = await deviceOfBookworm();
    storage.refuseWrites();

    logic.reading.start(bookId);
    await logic.reading.flush();

    expect(logic.reading.session.value).toHaveProperty("kind", "reading");
    expect(received(server)).toEqual([`bookworm start ${first}`]);
    expect(takeFaults()).toEqual([{ kind: "storageRefused", action: "write", error: "Error" }]);
  });

  test("nothing starts while no account is signed in", async () => {
    const { logic } = device().open();
    await logic.wake();

    logic.reading.start(bookId);

    expect(logic.reading.canStart.value).toBe(false);
    expect(logic.reading.session.value).toEqual({ kind: "none" });
  });

  test("a reading session starts only after the summary of the previous one is submitted", async () => {
    const { server, clock, logic } = await deviceOfBookworm();
    server.goDown();

    logic.reading.start(bookId);
    expect(logic.reading.canStart.value).toBe(false);
    logic.reading.start(bookId);
    expect(logic.reading.session.value).toHaveProperty("id", first);

    clock.advance(20 * minutes);
    logic.reading.stop();
    expect(logic.reading.canStart.value).toBe(false);
    logic.reading.start(bookId);
    expect(logic.reading.session.value).toHaveProperty("id", first);

    logic.reading.changeDraft("A fox outwits a crow.");
    logic.reading.submit();
    expect(logic.reading.canStart.value).toBe(true);
    logic.reading.start(bookId);
    expect(logic.reading.session.value).toMatchObject({ kind: "reading", id: second });
    expect(logic.reading.pendingWrites.value).toHaveLength(4);
  });

  test("a tab that holds an older record does not undo what another tab stored", async () => {
    const { clock, logic, open } = await deviceOfBookworm();
    const otherTab = open().logic;
    await otherTab.wake();
    logic.reading.start(bookId);
    await logic.reading.flush();
    await otherTab.storageChanged(recordKey);
    clock.advance(20 * minutes);
    logic.reading.stop();
    logic.reading.changeDraft("A fox outwits a crow.");

    clock.advance(5 * minutes);
    otherTab.reading.stop();

    const stopped = {
      kind: "awaitingSummary",
      stoppedAt: afterTwentyMinutes,
      draft: "A fox outwits a crow.",
    };
    expect(otherTab.reading.session.value).toMatchObject(stopped);
    expect(open().logic.reading.session.value).toMatchObject(stopped);
  });

  test("DEVICE-001 a tab whose storage refused a change takes over the later change of another tab", async () => {
    const { server, storage, clock, open } = await deviceOfBookworm();
    server.goDown();
    const ownStorage = tabStorage(storage);
    const tab = open(ownStorage).logic;
    await tab.signIn.signIn(asBookworm);
    const otherTab = open().logic;
    await otherTab.signIn.signIn(asBookworm);
    tab.reading.start(bookId);
    await otherTab.storageChanged(recordKey);
    ownStorage.refusing = true;
    clock.advance(20 * minutes);
    tab.reading.stop();
    expect(takeFaults()).toEqual([{ kind: "storageRefused", action: "write", error: "Error" }]);

    clock.advance(5 * minutes);
    otherTab.reading.stop();
    await tab.storageChanged(recordKey);
    ownStorage.refusing = false;
    tab.reading.changeDraft("A fox outwits a crow.");

    const later = { kind: "awaitingSummary", stoppedAt: afterTwentyFiveMinutes, draft: "A fox outwits a crow." };
    expect(tab.reading.session.value).toMatchObject(later);
    expect(open().logic.reading.session.value).toMatchObject(later);
  });

  test("DEVICE-001 a tab whose storage refused a change keeps it when the earlier change of another tab arrives", async () => {
    const { server, storage, clock, open } = await deviceOfBookworm();
    server.goDown();
    const ownStorage = tabStorage(storage);
    const tab = open(ownStorage).logic;
    await tab.signIn.signIn(asBookworm);
    const otherTab = open().logic;
    await otherTab.signIn.signIn(asBookworm);
    otherTab.reading.start(bookId);
    ownStorage.refusing = true;
    clock.advance(20 * minutes);
    tab.reading.stop();
    takeFaults();

    await tab.storageChanged(recordKey);

    expect(tab.reading.session.value).toMatchObject({ kind: "awaitingSummary", stoppedAt: afterTwentyMinutes });
  });

  test("a change under the key of another record is not taken over", async () => {
    const { logic, open } = await deviceOfBookworm();
    const otherTab = open().logic;
    await otherTab.wake();
    logic.reading.start(bookId);

    await otherTab.storageChanged(`dogear.reading.${storyteller.id}`);

    expect(otherTab.reading.session.value).toEqual({ kind: "none" });
  });

  test("a storage that refuses writes keeps the reading session when another tab changes the storage", async () => {
    const { storage, logic } = await deviceOfBookworm();
    storage.refuseWrites();
    logic.reading.start(bookId);

    await logic.storageChanged(recordKey);

    expect(logic.reading.session.value).toMatchObject({ kind: "reading", id: first });
    expect(takeFaults()).toEqual([{ kind: "storageRefused", action: "write", error: "Error" }]);
  });

  test("a page that missed the changes of another tab takes over the record and the sign-in", async () => {
    const { clock, logic, open } = await deviceOfBookworm();
    logic.reading.start(bookId);
    await logic.reading.flush();
    const otherTab = open().logic;
    await otherTab.wake();
    clock.advance(20 * minutes);
    otherTab.reading.stop();

    await logic.storageChanged(null);
    expect(logic.reading.session.value).toMatchObject({
      kind: "awaitingSummary",
      stoppedAt: afterTwentyMinutes,
    });

    await otherTab.signIn.signOut();
    await logic.storageChanged(null);
    expect(logic.signIn.state.value).toEqual({ kind: "signedOut" });
  });

  test("a tab sends the writes that another tab stored", async () => {
    const { server, logic, open } = await deviceOfBookworm();
    const otherTab = open().logic;
    await otherTab.wake();
    server.goDown();
    logic.reading.start(bookId);
    await logic.reading.flush();
    server.comeUp();

    await otherTab.storageChanged(recordKey);

    expect(received(server)).toEqual([`bookworm start ${first}`]);
    expect(otherTab.reading.pendingWrites.value).toEqual([]);
  });

  test("a change that another tab stored is taken over", async () => {
    const { server, logic, open } = await deviceOfBookworm();
    const otherTab = open().logic;
    await otherTab.wake();

    logic.reading.start(bookId);
    await logic.reading.flush();
    await otherTab.storageChanged(recordKey);

    expect(otherTab.reading.session.value).toMatchObject({ kind: "reading", id: first });
    expect(received(server)).toEqual([`bookworm start ${first}`]);
  });
});

describe("the elapsed reading time", () => {
  test("DEVICE-002 the elapsed reading time comes from the stored start, also after a restart", async () => {
    const { clock, logic, open } = await deviceOfBookworm();
    logic.reading.start(bookId);
    clock.advance(7 * minutes);

    const restarted = open().logic;

    expect(restarted.reading.elapsedMilliseconds.value).toBe(7 * minutes);
  });

  test("DEVICE-002 a tick reads the clock and counts nothing", async () => {
    const { clock, logic } = await deviceOfBookworm();
    logic.reading.start(bookId);

    logic.reading.tick();
    logic.reading.tick();
    logic.reading.tick();
    expect(logic.reading.elapsedMilliseconds.value).toBe(0);

    clock.advance(1_000);
    logic.reading.tick();
    expect(logic.reading.elapsedMilliseconds.value).toBe(1_000);
  });

  test("DEVICE-002 the elapsed reading time ends at the stored stop", async () => {
    const { clock, logic } = await deviceOfBookworm();
    logic.reading.start(bookId);
    clock.advance(20 * minutes);
    logic.reading.stop();

    clock.advance(30 * minutes);
    logic.reading.tick();

    expect(logic.reading.elapsedMilliseconds.value).toBe(20 * minutes);
  });
});

describe("the outbox", () => {
  test("DEVICE-003 a write is repeated until the core server confirms it", async () => {
    const { server, logic, scheduler } = await deviceOfBookworm();
    server.goDown();

    logic.reading.start(bookId);
    await logic.reading.flush();
    expect(logic.reading.pendingWrites.value).toHaveLength(1);
    expect(scheduler.delays()).toEqual([1_000]);

    scheduler.runNext();
    await settled();
    expect(logic.reading.pendingWrites.value).toHaveLength(1);
    expect(scheduler.delays()).toEqual([2_000]);

    server.comeUp();
    scheduler.runNext();
    await settled();
    expect(server.received).toEqual([
      {
        account: "bookworm",
        kind: "start",
        readingSessionId: first,
        content: { bookId, startedAt: CLOCK_START, goals: ["comprehension"] },
      },
    ]);
    expect(logic.reading.pendingWrites.value).toEqual([]);
    expect(scheduler.delays()).toEqual([]);
  });

  test("DEVICE-003 writes reach the core server in the order in which they were made", async () => {
    const { server, clock, logic } = await deviceOfBookworm();
    server.goDown();
    readAndSummarize(logic, clock, "A fox outwits a crow.");
    await logic.reading.flush();

    server.comeUp();
    await logic.wake();

    expect(server.received.map((write) => write.content)).toEqual([
      { bookId, startedAt: CLOCK_START, goals: ["comprehension"] },
      { stoppedAt: afterTwentyMinutes },
      { text: "A fox outwits a crow.", writtenAt: afterTwentyFiveMinutes },
    ]);
    expect(received(server)).toEqual([
      `bookworm start ${first}`,
      `bookworm stop ${first}`,
      `bookworm summary ${first}`,
    ]);
  });

  test("DEVICE-003 pending writes survive a restart and are sent when the app starts", async () => {
    const { server, clock, logic, open } = await deviceOfBookworm();
    server.goDown();
    logic.reading.start(bookId);
    clock.advance(20 * minutes);
    logic.reading.stop();

    const restarted = open().logic;
    server.comeUp();
    await restarted.wake();

    expect(received(server)).toEqual([`bookworm start ${first}`, `bookworm stop ${first}`]);
    expect(restarted.reading.pendingWrites.value).toEqual([]);
  });

  test("DEVICE-003 a rejected write leaves the outbox and its code is exposed", async () => {
    const { server, clock, logic, scheduler } = await deviceOfBookworm();
    server.rejectNext("summary", "summary_too_long");

    readAndSummarize(logic, clock, "A fox outwits a crow, at length.");
    await logic.reading.flush();

    const [rejection] = logic.reading.rejections.value;
    expect(rejection).toMatchObject({ code: "summary_too_long", kind: "summary", readingSessionId: first });
    expect(logic.reading.pendingWrites.value).toEqual([]);
    expect(scheduler.delays()).toEqual([]);
    expect(logic.reading.session.value).toMatchObject({
      kind: "awaitingSummary",
      draft: "A fox outwits a crow, at length.",
    });
  });

  test("a reader repairs a rejected summary and submits it again", async () => {
    const { server, clock, logic } = await deviceOfBookworm();
    server.rejectNext("summary", "summary_too_long");
    readAndSummarize(logic, clock, "A fox outwits a crow, at length.");
    await logic.reading.flush();

    logic.reading.changeDraft("A fox wins.");
    logic.reading.submit();
    await logic.reading.flush();

    expect(logic.reading.rejections.value).toEqual([]);
    expect(logic.reading.session.value).toMatchObject({ kind: "submitted", summary: "A fox wins." });
    expect(server.received.at(-1)).toMatchObject({ kind: "summary", content: { text: "A fox wins." } });
  });

  test("a rejection that a reader dismissed is gone, also after a restart", async () => {
    const { server, logic, open } = await deviceOfBookworm();
    server.rejectNext("start", "reading_session_conflict");
    logic.reading.start(bookId);
    await logic.reading.flush();
    const [rejection] = logic.reading.rejections.value;
    expect(open().logic.reading.rejections.value).toEqual([rejection]);

    if (rejection !== undefined) {
      logic.reading.dismissRejection(rejection);
    }

    expect(logic.reading.rejections.value).toEqual([]);
    expect(open().logic.reading.rejections.value).toEqual([]);
  });

  test("DEVICE-003 the outbox waits while no account is signed in, and sends after a sign-in", async () => {
    const { server, clock, logic, scheduler } = await deviceOfBookworm();
    logic.reading.start(bookId);
    await logic.reading.flush();
    server.endSignIn();

    clock.advance(20 * minutes);
    logic.reading.stop();
    await logic.reading.flush();
    expect(logic.signIn.state.value).toEqual({ kind: "signedOut" });
    expect(scheduler.delays()).toEqual([]);
    expect(received(server)).toEqual([`bookworm start ${first}`]);

    await logic.signIn.signIn(asBookworm);
    await logic.reading.flush();
    expect(logic.reading.session.value).toMatchObject({
      kind: "awaitingSummary",
      stoppedAt: afterTwentyMinutes,
    });
    expect(received(server)).toEqual([`bookworm start ${first}`, `bookworm stop ${first}`]);
  });

  test("the outbox sends on demand before a retry is due", async () => {
    const { server, logic, scheduler } = await deviceOfBookworm();
    server.goDown();
    logic.reading.start(bookId);
    await logic.reading.flush();

    server.comeUp();
    await logic.wake();

    expect(received(server)).toEqual([`bookworm start ${first}`]);
    expect(scheduler.delays()).toEqual([]);
  });

  test("a write that waits for its answer is not sent a second time", async () => {
    const { server, clock, logic } = await deviceOfBookworm();
    server.pause();

    logic.reading.start(bookId);
    clock.advance(20 * minutes);
    logic.reading.stop();
    server.resume();
    await logic.reading.flush();

    expect(received(server)).toEqual([`bookworm start ${first}`, `bookworm stop ${first}`]);
  });

  test("after an answer of the core server the next retry waits one second", async () => {
    const { server, clock, logic, scheduler } = await deviceOfBookworm();
    server.goDown();
    logic.reading.start(bookId);
    await logic.reading.flush();
    scheduler.runNext();
    await settled();
    server.comeUp();
    await logic.wake();

    server.goDown();
    clock.advance(20 * minutes);
    logic.reading.stop();
    await logic.reading.flush();

    expect(scheduler.delays()).toEqual([1_000]);
  });
});

describe("DEVICE-016 the goals of a reading session", () => {
  const startsReceived = (server: FakeCoreServer): unknown[] =>
    server.received.filter((write) => write.kind === "start").map((write) => write.content);

  test("DEVICE-016 a start without a connection keeps its goals when the reader chooses others before it is sent", async () => {
    const { server, logic } = await deviceOfBookworm();
    await logic.wake();
    server.pause();
    const chosen = logic.settings.goals.toggle("vocabulary");
    server.goDown();
    logic.reading.start(bookId);
    server.resume();
    await chosen;
    server.comeUp();

    await logic.wake();

    expect(logic.settings.goals.chosen.value).toEqual(["vocabulary", "comprehension"]);
    expect(startsReceived(server)).toEqual([{ bookId, startedAt: CLOCK_START, goals: ["comprehension"] }]);
  });

  test("DEVICE-016 a change during a reading session counts from the next one", async () => {
    const { server, clock, logic } = await deviceOfBookworm();
    logic.reading.start(bookId);
    await logic.settings.goals.toggle("vocabulary");
    expect(logic.reading.sessions.value[0]?.goals).toEqual(["comprehension"]);

    logic.reading.stop();
    logic.reading.changeDraft("A fox outwits a crow.");
    logic.reading.submit();
    clock.advance(minutes);
    logic.reading.start(bookId);
    await logic.reading.flush();

    expect(startsReceived(server)).toMatchObject([
      { goals: ["comprehension"] },
      { goals: ["vocabulary", "comprehension"] },
    ]);
  });

  test("DEVICE-016 a restart keeps the goals of a start that waits", async () => {
    const { server, logic, open } = await deviceOfBookworm();
    server.goDown();
    logic.reading.start(bookId);

    const restarted = open().logic;

    expect(restarted.reading.pendingWrites.value).toMatchObject([{ goals: ["comprehension"] }]);
  });
});

describe("the writes that wait", () => {
  test("a write that is under way does not wait", async () => {
    const { server, logic } = await deviceOfBookworm();
    server.pause();

    logic.reading.start(bookId);

    expect(logic.reading.pendingWrites.value).toHaveLength(1);
    expect(logic.reading.waitingWrites.value).toEqual([]);
    server.resume();
    await logic.reading.flush();
  });

  test("a write waits from the moment the core server leaves it unanswered until it answers", async () => {
    const { server, clock, logic } = await deviceOfBookworm();
    server.goDown();
    logic.reading.start(bookId);
    await logic.reading.flush();
    expect(logic.reading.waitingWrites.value).toMatchObject([{ kind: "start" }]);

    clock.advance(20 * minutes);
    logic.reading.stop();
    expect(logic.reading.waitingWrites.value).toMatchObject([{ kind: "start" }, { kind: "stop" }]);

    server.comeUp();
    await logic.wake();
    expect(logic.reading.waitingWrites.value).toEqual([]);
  });

  test("the writes wait while the core server has not confirmed the sign-in", async () => {
    const { server, logic, open } = await deviceOfBookworm();
    server.goDown();
    logic.reading.start(bookId);

    const restarted = open().logic;

    expect(restarted.reading.waitingWrites.value).toMatchObject([{ kind: "start" }]);
  });

  test("a device without pending writes has none that wait, with or without a confirmed sign-in", async () => {
    const { server, logic, open } = await deviceOfBookworm();
    logic.reading.start(bookId);
    await logic.reading.flush();
    server.goDown();

    expect(open().logic.reading.waitingWrites.value).toEqual([]);
  });
});

describe("a device that accounts share", () => {
  test("DEVICE-004 the state of one account is neither shown nor sent while another is signed in", async () => {
    const { server, logic, scheduler } = await deviceOfBookworm();
    server.goDown();
    logic.reading.start(bookId);
    await logic.reading.flush();
    server.comeUp();

    await logic.signIn.signOut();
    await logic.signIn.signIn(asStoryteller);
    await logic.reading.flush();
    expect(scheduler.delays()).toEqual([]);
    expect(logic.reading.session.value).toEqual({ kind: "none" });
    expect(logic.reading.pendingWrites.value).toEqual([]);
    expect(received(server)).toEqual([]);

    logic.reading.start(bookId);
    await logic.reading.flush();
    expect(received(server)).toEqual([`storyteller start ${second}`]);

    await logic.signIn.signOut();
    await logic.signIn.signIn(asBookworm);
    await logic.reading.flush();
    expect(logic.reading.session.value).toMatchObject({ kind: "reading", id: first });
    expect(received(server)).toEqual([`storyteller start ${second}`, `bookworm start ${first}`]);
  });

  test("DEVICE-004 nothing is sent before the core server has said who is signed in", async () => {
    const { server, logic, open } = await deviceOfBookworm();
    server.goDown();
    logic.reading.start(bookId);
    await logic.reading.flush();

    server.holdSignIn(storyteller);
    server.comeUp();
    const restarted = open().logic;
    await restarted.reading.flush();
    expect(restarted.reading.session.value).toMatchObject({ kind: "reading", id: first });
    expect(received(server)).toEqual([]);

    await restarted.wake();
    expect(restarted.signIn.state.value).toEqual({ kind: "signedIn", account: storyteller });
    expect(restarted.reading.session.value).toEqual({ kind: "none" });
    expect(received(server)).toEqual([]);
  });

  test("DEVICE-004 nothing is sent while another account signs in", async () => {
    const { server, logic, scheduler } = await deviceOfBookworm();
    server.goDown();
    logic.reading.start(bookId);
    await logic.reading.flush();
    server.comeUp();
    server.pause();

    const signingIn = logic.signIn.signIn(asStoryteller);
    scheduler.runNext();
    server.resume();
    await signingIn;
    await logic.reading.flush();

    expect(logic.signIn.state.value).toEqual({ kind: "signedIn", account: storyteller });
    expect(received(server)).toEqual([]);
  });

  test("DEVICE-004 a check during the sign-in of another account does not bring the first one back", async () => {
    const { server, logic } = await deviceOfBookworm();
    server.goDown();
    logic.reading.start(bookId);
    await logic.reading.flush();
    server.comeUp();
    server.pause();

    const signingIn = logic.signIn.signIn(asStoryteller);
    const waking = logic.wake();
    server.resume();
    await signingIn;
    await waking;
    await logic.reading.flush();

    expect(logic.signIn.state.value).toEqual({ kind: "signedIn", account: storyteller });
    expect(received(server)).toEqual([]);
  });

  test("DEVICE-004 a sign-in of another account in another tab is taken over", async () => {
    const { server, logic, open } = await deviceOfBookworm();
    const otherTab = open().logic;
    await otherTab.wake();
    server.goDown();
    otherTab.reading.start(bookId);
    await otherTab.reading.flush();
    server.comeUp();

    await logic.signIn.signOut();
    await logic.signIn.signIn(asStoryteller);
    await otherTab.storageChanged("dogear.account");

    expect(otherTab.signIn.state.value).toEqual({ kind: "signedIn", account: storyteller });
    expect(otherTab.reading.session.value).toEqual({ kind: "none" });
    expect(received(server)).toEqual([]);
  });

  test("DEVICE-004 a stored record that another account made is absent", async () => {
    const { server, storage, logic } = await deviceOfBookworm();
    server.goDown();
    logic.reading.start(bookId);
    server.comeUp();
    storage.setItem(
      `dogear.reading.${storyteller.id}`,
      storage.getItem(`dogear.reading.${bookworm.id}`) ?? "",
    );

    await logic.signIn.signOut();
    await logic.signIn.signIn(asStoryteller);
    await logic.reading.flush();

    expect(logic.reading.session.value).toEqual({ kind: "none" });
    expect(received(server)).toEqual([]);
    expect(takeFaults()).toEqual([{ kind: "unreadableStoredValue", value: "readingSession" }]);
  });
});

describe("what the screens show", () => {
  test("the screen follows the sign-in and the reading session", async () => {
    const { clock, open } = device();
    const { logic } = open();
    const screens: string[] = [logic.view.screen.value];
    const see = (): number => screens.push(logic.view.screen.value);

    await logic.wake();
    see();
    await logic.signIn.signIn(asBookworm);
    see();
    logic.reading.start(bookId);
    see();
    clock.advance(20 * minutes);
    logic.reading.stop();
    see();
    logic.reading.markScanned(true);
    see();
    logic.reading.changeDraft("A fox outwits a crow.");
    logic.reading.submit();
    see();
    logic.view.showBooks();
    see();

    expect(screens).toEqual(["checkingSignIn", "signIn", "books", "reading", "scan", "summary", "submitted", "books"]);
  });

  test("the next submitted reading session is shown after the reader left the previous one", async () => {
    const { clock, logic } = await deviceOfBookworm();
    readAndSummarize(logic, clock, "A fox outwits a crow.");
    logic.view.showBooks();

    readAndSummarize(logic, clock, "The crow learns a lesson.");

    expect(logic.view.screen.value).toBe("submitted");
  });

  test("the reader who left the submitted reading session sees the books after a restart", async () => {
    const { clock, logic, open } = await deviceOfBookworm();
    readAndSummarize(logic, clock, "A fox outwits a crow.");
    await logic.reading.flush();
    logic.view.showBooks();

    const restarted = open().logic;
    await restarted.wake();

    expect(restarted.view.screen.value).toBe("books");
  });

  test("a restart before the reader leaves the submitted reading session shows it again", async () => {
    const { clock, logic, open } = await deviceOfBookworm();
    readAndSummarize(logic, clock, "A fox outwits a crow.");
    await logic.reading.flush();

    const restarted = open().logic;
    await restarted.wake();

    expect(restarted.view.screen.value).toBe("submitted");
  });

  test("another tab shows the books after the reader left the submitted reading session", async () => {
    const { clock, logic, open } = await deviceOfBookworm();
    readAndSummarize(logic, clock, "A fox outwits a crow.");
    await logic.reading.flush();
    const other = open().logic;
    await other.wake();
    expect(other.view.screen.value).toBe("submitted");

    logic.view.showBooks();
    other.reading.reload();

    expect(other.view.screen.value).toBe("books");
  });

  test("a summary that the core server rejects shows the summary again after the reader left", async () => {
    const { server, clock, logic } = await deviceOfBookworm();
    server.rejectNext("summary", "summary_too_long");
    readAndSummarize(logic, clock, "A fox outwits a crow.");
    logic.view.showBooks();
    await logic.reading.flush();

    expect(logic.view.screen.value).toBe("summary");
    expect(logic.view.draft.value).toBe("A fox outwits a crow.");
  });

  test("leaving a screen other than the submitted summary changes nothing", async () => {
    const { logic } = await deviceOfBookworm();
    logic.reading.start(bookId);

    logic.view.showBooks();

    expect(logic.view.screen.value).toBe("reading");
  });

  test("the reading session is told with its book, its reading time, its draft and its summary", async () => {
    const { clock, logic } = await deviceOfBookworm();
    await settled();
    logic.reading.start(bookId);
    clock.advance(20 * minutes + 5_000);
    logic.reading.tick();
    expect([logic.view.bookTitle.value, logic.view.elapsed.value]).toEqual(["The Fox and the Crow", "20:05"]);

    logic.reading.stop();
    logic.reading.changeDraft("A fox");
    expect([logic.view.draft.value, logic.view.summary.value]).toEqual(["A fox", ""]);

    logic.reading.submit();
    expect([logic.view.draft.value, logic.view.summary.value]).toEqual(["", "A fox"]);
  });

  test("the reading time is told in words in the language of the app, and the summary hint is one message", async () => {
    const { clock, logic } = await deviceOfBookworm();
    await settled();
    logic.reading.start(bookId);
    clock.advance(30_000);
    logic.reading.tick();
    expect(logic.view.readFor.value).toEqual({ message: "readForUnderMinute", values: {} });

    clock.advance(23 * minutes);
    logic.reading.tick();
    expect(logic.view.readFor.value).toEqual({ message: "readFor", values: { time: "23 minutes" } });
    locale.value = "nl";
    expect(logic.view.readFor.value).toEqual({ message: "readFor", values: { time: "23 minuten" } });
    locale.value = "en";
    expect(logic.view.summaryHint.value).toBe("summaryHint");
  });

  test("the reading time is told with the number of pages that were read", async () => {
    const { clock, logic, server } = await deviceOfBookworm();
    await settled();
    logic.reading.start(bookId);
    clock.advance(30_000);
    logic.reading.stop();
    await settled();

    server.nextScanReads([{ number: 12, words: 11 }]);
    logic.scanning.add(pagePhoto());
    // The number is not final while a photo is read.
    expect(logic.view.readFor.value).toEqual({ message: "readPagesForUnderMinute", values: { pages: "…" } });
    await settled();
    expect(logic.view.readFor.value).toEqual({ message: "readPageForUnderMinute", values: {} });

    // A numbered page counts once, and each page without a number counts.
    server.nextScanReads([{ number: 12, words: 11 }, { words: 5 }]);
    logic.scanning.add(pagePhoto());
    await settled();
    expect(logic.view.readFor.value).toEqual({ message: "readPagesForUnderMinute", values: { pages: "2" } });
  });

  test("the screen is the one that the reader chose, until a reading session or a sign-out takes over", async () => {
    const { logic } = await deviceOfBookworm();
    await settled();

    logic.navigation.open("account");
    expect(logic.view.screen.value).toBe("account");

    logic.reading.start(bookId);
    expect(logic.view.screen.value).toBe("reading");
  });

  test("the reader who leaves the submitted summary returns to the books, wherever the history stands", async () => {
    const { logic, clock, history } = await deviceOfBookworm();
    await settled();
    readAndSummarize(logic, clock, "A fox outwits a crow.");
    logic.navigation.open("account");
    expect(logic.view.screen.value).toBe("submitted");

    logic.view.showBooks();
    await history.moved();

    expect(logic.view.screen.value).toBe("books");
    expect(history.current()).toBe(0);
  });

  test("a sign-out returns to the root, and the next sign-in shows the books", async () => {
    const { logic, history } = await deviceOfBookworm();
    await settled();
    logic.navigation.open("account");

    await logic.signOut.signOut();
    await history.moved();

    expect(logic.view.screen.value).toBe("signIn");
    expect(history.entry().path).toBe("/");
    await logic.signIn.signIn(asBookworm);
    expect(logic.view.screen.value).toBe("books");
  });

  test("a candidate that fills the form opens the screen that checks the book", async () => {
    const { logic } = await deviceOfBookworm();
    await settled();
    logic.navigation.open("findBook");
    logic.books.search.changeText("fox");
    await logic.books.search.find();

    logic.books.search.choose(0);

    expect(logic.view.screen.value).toBe("checkBook");
    expect(logic.books.form.title.value).toBe("The Fox and the Crow");
  });

  test("a book that is added returns to the books and is told there until the reader leaves them", async () => {
    const { logic, history } = await deviceOfBookworm();
    await settled();
    logic.navigation.open("findBook");
    logic.navigation.open("checkBook");
    logic.books.form.changeTitle("The Tortoise and the Hare");

    await logic.books.form.submit();
    await history.moved();

    expect(logic.view.screen.value).toBe("books");
    expect(logic.books.added.value).toBe("bookAdded");
    logic.navigation.open("account");
    expect(logic.books.added.value).toBeNull();
  });

  test("a book that the core server adds after the reader left the form does not take the reader back to the books", async () => {
    const { logic } = await deviceOfBookworm();
    await settled();
    logic.navigation.open("findBook");
    logic.navigation.open("checkBook");
    logic.books.form.changeTitle("The Tortoise and the Hare");
    const adding = logic.books.form.submit();
    logic.navigation.open("account");

    await adding;

    expect(logic.view.screen.value).toBe("account");
  });

  test("SCREEN-009 what a reader typed stays when the reader leaves a screen, and what the screen said goes", async () => {
    const { logic } = await deviceOfBookworm();
    await settled();
    logic.navigation.open("findBook");
    logic.books.search.changeText("fox");
    await logic.books.search.find();
    logic.navigation.open("checkBook");
    logic.books.form.changePageCount("many");
    await logic.books.form.submit();
    expect(logic.books.form.failure.value).not.toBeNull();

    logic.navigation.back();
    await settled();
    logic.navigation.open("account");

    expect(logic.books.form.failure.value).toBeNull();
    expect(logic.books.form.pageCount.value).toBe("many");
    expect(logic.books.search.text.value).toBe("fox");
    expect(logic.books.search.candidates.value).toHaveLength(2);
  });

  test("a book that the list does not hold has no title to show", async () => {
    const { logic } = await deviceOfBookworm();
    await settled();

    logic.reading.start(fakeBookId(9));

    expect(logic.view.bookTitle.value).toBe("");
  });

  test("the messages of the book form go when the reader leaves the books", async () => {
    const { logic } = await deviceOfBookworm();
    await settled();
    logic.books.form.changeTitle("The Tortoise and the Hare");
    await logic.books.form.submit();
    expect(logic.books.added.value).toBe("bookAdded");

    logic.reading.start(bookId);

    expect(logic.books.added.value).toBeNull();
  });

  test("the sign-in form is emptied when another tab signs an account in", async () => {
    const { server, open } = device();
    const { logic } = open();
    await logic.wake();
    logic.signInForm.changeName("bookworm");
    logic.signInForm.changePassword("a wrong password");
    await logic.signInForm.submit();
    expect(logic.signInForm.failure.value).toBe("rejectionCredentials");

    server.holdSignIn(bookworm);
    await logic.storageChanged(null);

    expect(logic.view.screen.value).toBe("books");
    expect([logic.signInForm.name.value, logic.signInForm.password.value]).toEqual(["", ""]);
    expect(logic.signInForm.failure.value).toBeNull();
  });

  test("the books and the form stay while the core server confirms the same account once more", async () => {
    const { server, logic } = await deviceOfBookworm();
    await settled();
    logic.books.form.changeTitle("The Tortoise and the Hare");
    server.pause();

    // The page returns from the back/forward cache.
    const changed = logic.storageChanged(null);

    expect(logic.signIn.state.value.kind).toBe("unknown");
    expect(logic.view.screen.value).toBe("books");
    server.resume();
    await changed;
    expect(logic.view.screen.value).toBe("books");
    expect(logic.books.form.title.value).toBe("The Tortoise and the Hare");
    expect(logic.books.list.value).toEqual([fox]);
  });

  test("DEVICE-010 the app shows nothing of the account before when another tab signed another account in", async () => {
    const { server, storage, logic } = await deviceOfBookworm();
    await settled();
    logic.books.form.changeTitle("The Tortoise and the Hare");
    storage.setItem("dogear.account", JSON.stringify(storyteller));
    server.holdSignIn(storyteller);
    server.pause();

    const changed = logic.storageChanged("dogear.account");

    expect(logic.view.screen.value).toBe("books");
    expect(logic.signOut.accountName.value).toBe(storyteller.name);
    expect(logic.books.list.value).toEqual([]);
    expect(logic.books.form.title.value).toBe("");
    server.resume();
    await changed;
    await settled();
    expect(logic.view.screen.value).toBe("books");
    expect(logic.books.list.value).toEqual([fox]);
  });

  test("DEVICE-007 a refused start keeps the reader reading, with the time that they read", async () => {
    const { server, clock, logic, open } = await deviceOfBookworm();
    server.rejectNext("start", "reading_session_conflict");
    logic.reading.start(bookId);
    await logic.reading.flush();

    clock.advance(20 * minutes);
    logic.reading.tick();

    expect(logic.view.screen.value).toBe("reading");
    expect(logic.view.elapsed.value).toBe("20:00");
    expect(logic.reading.rejections.value).toMatchObject([{ code: "reading_session_conflict" }]);
    expect(open().logic.view.screen.value).toBe("reading");
  });

  test("a reading session whose start was refused for good does not call its summary saved, and sends nothing", async () => {
    const { server, clock, logic } = await deviceOfBookworm();
    server.goDown();
    readAndSummarize(logic, clock, "A fox outwits a crow.");
    await logic.reading.flush();
    expect(logic.view.summarySaved.value).toBe(true);
    server.comeUp();
    server.rejectNext("start", "reading_session_conflict");

    await logic.wake();
    await settled();

    expect(logic.reading.rejections.value).toMatchObject([{ kind: "start", code: "reading_session_conflict" }]);
    expect(received(server)).toEqual([]);
    expect(logic.view.screen.value).toBe("submitted");
    expect(logic.view.summarySaved.value).toBe(false);
    expect(logic.quiz.state.value).toBe("none");
  });

  test("the check of the sign-in says so when the core server does not answer", async () => {
    const { server, open } = device();
    server.goDown();
    const { logic } = open();
    expect(logic.view.checkingNotice.value).toBe("serverChecking");

    await logic.wake();

    expect(logic.view.checkingNotice.value).toBe("serverUnreachable");
  });

  test("SCREEN-003 a write that waits is told with the reason: no answer, or a server that cannot save it", async () => {
    const { server, logic } = await deviceOfBookworm();
    expect(logic.view.unsentNotice.value).toBeNull();
    server.failNext("start");

    logic.reading.start(bookId);
    expect(logic.view.unsentNotice.value).toBeNull();
    await logic.reading.flush();
    expect(logic.view.unsentNotice.value).toBe("unsentFailed");

    server.goDown();
    await logic.reading.flush();
    expect(logic.view.unsentNotice.value).toBe("unsentUnreachable");

    server.comeUp();
    await logic.reading.flush();
    expect(logic.view.unsentNotice.value).toBeNull();
  });

  test("SCREEN-003 a core server that is unreachable is told before one that cannot save", async () => {
    const { server, clock, logic } = await deviceOfBookworm();
    server.leaveUnanswered(first);
    readAndSummarize(logic, clock, "A fox outwits a crow.");
    server.failNext("start");
    logic.reading.start(bookId);
    await logic.reading.flush();

    expect([...logic.reading.waitingCauses.value.values()]).toEqual(["unreachable", "failed"]);
    expect(logic.view.unsentNotice.value).toBe("unsentUnreachable");
  });

  test("SCREEN-003 a write that waits for the check of the sign-in alone is told once the check fails", async () => {
    const { server, logic, open } = await deviceOfBookworm();
    server.goDown();
    logic.reading.start(bookId);

    const restarted = open().logic;
    expect(restarted.view.unsentNotice.value).toBeNull();
    await restarted.wake();

    expect(restarted.view.unsentNotice.value).toBe("unsentUnreachable");
  });

  test.each([
    [3_499, null, null, true],
    [3_500, "500", "summaryNearLimit", true],
    [3_999, "1", "summaryNearLimit", true],
    [4_000, "0", "summaryNearLimit", true],
    [4_001, "1", "rejectionSummaryTooLong", false],
  ])("SCREEN-026 a draft of %i characters tells the room that is left", async (length, count, notice, canHandIn) => {
    const { logic } = await deviceOfBookworm();
    logic.reading.start(bookId);
    logic.reading.stop();
    logic.reading.changeDraft(` ${"🦊".repeat(length)}\n`);

    expect(logic.view.summaryRoom.value?.values.count ?? null).toBe(count);
    expect(logic.view.summaryRoomNotice.value).toBe(notice);
    expect(logic.view.canHandIn.value).toBe(canHandIn);

    logic.reading.submit();
    expect(logic.reading.session.value.kind).toBe(canHandIn ? "submitted" : "awaitingSummary");
  });
});

describe("what the core server lacks or refuses", () => {
  const summary = "A fox outwits a crow.";
  const everyWrite = [`bookworm start ${first}`, `bookworm stop ${first}`, `bookworm summary ${first}`];

  /** Run the retries that wait, one after the other. */
  async function runRetries(scheduler: FakeScheduler, rounds: number): Promise<void> {
    for (let round = 0; round < rounds; round += 1) {
      scheduler.runNext();
      await settled();
    }
  }

  test("DEVICE-003 a book that the core server does not know is asked for again until it does", async () => {
    const { server, logic, scheduler } = await deviceOfBookworm();
    server.rejectNext("start", "book_unknown");
    logic.reading.start(bookId);
    await logic.reading.flush();

    expect(logic.view.screen.value).toBe("reading");
    expect(logic.view.unsentNotice.value).toBe("unsentFailed");
    expect(logic.reading.rejections.value).toEqual([]);
    expect(scheduler.delays()).toEqual([1_000]);
    await runRetries(scheduler, 1);

    expect(received(server)).toEqual([`bookworm start ${first}`]);
    expect(logic.view.unsentNotice.value).toBeNull();
  });

  test("DEVICE-003 a core server that fails is asked ever further apart, up to a minute", async () => {
    const { server, logic, scheduler } = await deviceOfBookworm();
    server.leaveUnanswered(first);
    logic.reading.start(bookId);
    await logic.reading.flush();
    const delays: number[] = [];
    for (let round = 0; round < 8; round += 1) {
      delays.push(...scheduler.delays());
      await runRetries(scheduler, 1);
    }

    expect(delays).toEqual([1_000, 2_000, 4_000, 8_000, 16_000, 32_000, 60_000, 60_000]);
  });

  test("DEVICE-006 a reading session that is lost before its stop is recorded whole", async () => {
    const { server, clock, logic } = await deviceOfBookworm();
    logic.reading.start(bookId);
    await logic.reading.flush();
    server.loseReadingSession(first);

    clock.advance(20 * minutes);
    logic.reading.stop();
    logic.reading.changeDraft(summary);
    logic.reading.submit();
    await logic.reading.flush();
    await logic.reading.flush();

    expect(received(server)).toEqual([`bookworm start ${first}`, ...everyWrite]);
    expect(logic.reading.rejections.value).toEqual([]);
  });

  test("DEVICE-006 a reading session that is lost before its summary is recorded whole", async () => {
    const { server, logic } = await deviceOfBookworm();
    logic.reading.start(bookId);
    logic.reading.stop();
    await logic.reading.flush();
    server.loseReadingSession(first);

    logic.reading.changeDraft(summary);
    logic.reading.submit();
    await logic.reading.flush();

    expect(received(server).slice(2)).toEqual(everyWrite);
    expect(logic.reading.pendingWrites.value).toEqual([]);
  });

  test("DEVICE-006 a stop that is lost is sent again before the summary", async () => {
    const { server, logic } = await deviceOfBookworm();
    logic.reading.start(bookId);
    logic.reading.stop();
    await logic.reading.flush();
    server.loseStop(first);

    logic.reading.changeDraft(summary);
    logic.reading.submit();
    await logic.reading.flush();

    expect(received(server).slice(2)).toEqual(everyWrite.slice(1));
  });

  test.each([
    ["the reading session", (server: FakeCoreServer) => server.loseReadingSession, 3],
    ["its stop", (server: FakeCoreServer) => server.loseStop, 2],
  ])("DEVICE-006 %s that is lost before the score is read is sent again, and the score arrives", async (_name, lossOf, sentAgain) => {
    const { server, clock, logic, scheduler } = await deviceOfBookworm();
    server.withholdAssessments();
    await readPageAndSummarize(logic, clock, summary);
    await logic.reading.flush();
    await settled();
    lossOf(server)(first);
    server.assess();

    await runRetries(scheduler, 4);

    expect(received(server)).toHaveLength(3 + sentAgain);
    expect(logic.quiz.score.value).not.toBeNull();
  });

  test("DEVICE-006 a photo of a reading session that is lost is recorded after it", async () => {
    const { server, logic, scheduler } = await deviceOfBookworm();
    logic.reading.start(bookId);
    logic.reading.stop();
    await logic.reading.flush();
    server.loseReadingSession(first);

    logic.scanning.add(pagePhoto());
    await settled();
    await runRetries(scheduler, 2);

    expect(received(server)).toHaveLength(4);
    expect(logic.scanning.photos.value).toMatchObject([{ message: "pageRead" }]);
  });

  test("DEVICE-006 a core server that loses the reading session each time is asked ever further apart", async () => {
    const { server, clock, logic, scheduler } = await deviceOfBookworm();
    readAndSummarize(logic, clock, summary);
    await logic.reading.flush();
    await settled();
    const sent: number[] = [];
    for (let round = 0; round < 4; round += 1) {
      server.loseReadingSession(first);
      await logic.quiz.refresh();
      await settled();
      sent.push(Math.max(...scheduler.delays()));
      await runRetries(scheduler, scheduler.delays().length);
    }

    expect(sent).toEqual([1_000, 2_000, 4_000, 8_000]);
  });

  test("DEVICE-006 a summary that the core server holds in another form is kept, and no request follows", async () => {
    const { server, clock, logic, open } = await deviceOfBookworm();
    logic.reading.start(bookId);
    clock.advance(20 * minutes);
    logic.reading.stop();
    await logic.reading.flush();
    // Another summary arrives for the same reading session, as from a copy of the device.
    await server.submitSummary(first, { text: "The crow learns.", writtenAt: afterTwentyMinutes });

    logic.reading.changeDraft(summary);
    logic.reading.submit();
    await logic.reading.flush();
    await settled();

    expect(logic.reading.pendingWrites.value).toEqual([]);
    expect(received(server)).toHaveLength(3);
    expect(logic.reading.rejections.value).toMatchObject([{ code: "reading_session_not_awaiting_summary" }]);
    expect(open().logic.view.summary.value).toBe(summary);
  });

  test("DEVICE-007 the next reading session leaves a refused one in the list, until it is accepted", async () => {
    const { server, clock, logic, open } = await deviceOfBookworm();
    server.rejectNext("start", "reading_session_conflict");
    readAndSummarize(logic, clock, summary);
    await logic.reading.flush();
    logic.view.showBooks();
    logic.reading.start(bookId);
    await logic.reading.flush();

    const listed = { id: first, title: fox.title, summary, reason: "rejectionReadingSessionConflict", refused: true };
    expect(logic.unsaved.sessions.value).toMatchObject([listed]);
    expect(open().logic.reading.sessions.value.map(({ id }) => id)).toEqual([first, second]);

    logic.unsaved.tryAgain(first);
    await logic.reading.flush();
    await settled();

    expect(received(server).slice(1)).toEqual(everyWrite);
    expect(logic.unsaved.sessions.value).toEqual([]);
    // It is confirmed and shows nowhere, so the device forgets it.
    expect(logic.reading.sessions.value.map(({ id }) => id)).toEqual([second]);
  });

  test("DEVICE-007 a reading session is discarded only after the question, and does not come back", async () => {
    const { server, clock, logic, open } = await deviceOfBookworm();
    server.rejectNext("start", "reading_session_conflict");
    readAndSummarize(logic, clock, summary);
    await logic.reading.flush();
    logic.view.showBooks();

    logic.unsaved.discard();
    expect(logic.unsaved.sessions.value).toHaveLength(1);
    logic.unsaved.ask(first);
    logic.unsaved.cancel();
    logic.unsaved.discard();
    expect(logic.unsaved.sessions.value).toHaveLength(1);
    logic.unsaved.ask(first);
    logic.unsaved.discard();

    expect(logic.unsaved.sessions.value).toEqual([]);
    expect(open().logic.reading.sessions.value).toEqual([]);
  });

  test("a refused summary of an earlier reading session opens again and is handed in", async () => {
    const { server, clock, logic } = await deviceOfBookworm();
    server.goDown();
    readAndSummarize(logic, clock, summary);
    logic.view.showBooks();
    logic.reading.start(bookId);
    await logic.reading.flush();
    server.comeUp();
    server.rejectNext("summary", "summary_too_long");
    await logic.reading.flush();
    logic.reading.stop();
    logic.reading.changeDraft("The crow learns.");
    logic.reading.submit();
    logic.view.showBooks();
    await logic.reading.flush();
    expect(logic.unsaved.sessions.value).toMatchObject([{ id: first, canChange: true }]);

    logic.unsaved.change(first);
    expect(logic.view.screen.value).toBe("summary");
    logic.reading.changeDraft("A fox wins.");
    logic.reading.submit();
    await logic.reading.flush();

    expect(server.received.at(-1)).toMatchObject({ readingSessionId: first, content: { text: "A fox wins." } });
    expect(logic.unsaved.sessions.value).toEqual([]);
  });

  test("SCREEN-027 a reading session that is on its way is not listed, and one that failed is", async () => {
    const { server, clock, logic } = await deviceOfBookworm();
    server.pause();
    readAndSummarize(logic, clock, summary);
    expect(logic.unsaved.sessions.value).toEqual([]);
    server.resume();
    await logic.reading.flush();
    expect(logic.unsaved.sessions.value).toEqual([]);

    server.goDown();
    readAndSummarize(logic, clock, summary);
    await logic.reading.flush();

    expect(logic.unsaved.sessions.value).toMatchObject([
      { id: second, reason: "unsavedUnreachable", refused: false, readFor: { message: "readFor" } },
    ]);
  });

  test("DEVICE-009 a reading session without an answer holds back no other, before or after it", async () => {
    const { server, clock, logic } = await deviceOfBookworm();
    server.leaveUnanswered(second);
    readAndSummarize(logic, clock, summary);
    readAndSummarize(logic, clock, summary);
    readAndSummarize(logic, clock, summary);
    logic.reading.finishBook(bookId);
    await logic.reading.flush();
    await logic.reading.flush();

    const third = fakeUuid(3);
    expect(received(server)).toEqual([
      ...everyWrite,
      `bookworm start ${third}`,
      `bookworm stop ${third}`,
      `bookworm summary ${third}`,
      `bookworm finish ${bookId}`,
    ]);
  });

  test("DEVICE-004 what is sent again waits for the sign-in of its account", async () => {
    const { server, clock, logic, scheduler } = await deviceOfBookworm();
    readAndSummarize(logic, clock, summary);
    await logic.reading.flush();
    server.loseReadingSession(first);
    logic.reading.sendAgain(first, "start");
    await logic.signIn.signOut();
    await logic.signIn.signIn(asStoryteller);
    await runRetries(scheduler, 3);

    expect(received(server)).toEqual(everyWrite);
  });
});

describe("the photos of a reading session that is stuck, discarded or held by two tabs", () => {
  const summary = "A fox outwits a crow.";

  /** Two tabs of one browser, which share the storage and the photos. */
  function tabs() {
    const made = device();
    made.server.holdSignIn(bookworm);
    const photoStore = fakePhotoStore();
    return { ...made, photoStore, openTab: () => made.open(made.storage, photoStore) };
  }

  /** Hand in a reading session with a photo, of which the core server refused the start. */
  async function refusedWithPhoto(logic: Logic, server: FakeCoreServer): Promise<void> {
    await logic.wake();
    server.rejectNext("start", "reading_session_conflict");
    logic.reading.start(bookId);
    await logic.reading.flush();
    logic.reading.stop();
    logic.scanning.add(pagePhoto());
    await settled();
    logic.reading.changeDraft(summary);
    logic.reading.submit();
    logic.view.showBooks();
  }

  test("DEVICE-007 discarding sends none of the photos that waited, and deletes them", async () => {
    const { server, photoStore, openTab } = tabs();
    const { logic } = openTab();
    await refusedWithPhoto(logic, server);
    expect(photoStore.records.size).toBe(1);

    logic.unsaved.ask(first);
    logic.unsaved.discard();
    await settled();

    expect(server.scans).toEqual([]);
    expect(photoStore.records.size).toBe(0);
  });

  test("DEVICE-007 a photo that one tab discarded does not come back through another", async () => {
    const { server, photoStore, openTab } = tabs();
    const { logic } = openTab();
    await refusedWithPhoto(logic, server);
    const other = openTab().logic;
    await other.wake();
    await settled();
    server.goDown();

    logic.unsaved.ask(first);
    logic.unsaved.discard();
    await other.storageChanged(recordKey);
    await settled();

    expect(server.scans).toEqual([]);
    expect(photoStore.records.size).toBe(0);
    expect(other.scanning.unread.value).toBe(false);
  });

  test("DEVICE-006 a tab forgets no reading session whose photo waits in another tab", async () => {
    const { server, openTab } = tabs();
    const { logic } = openTab();
    await logic.wake();
    const other = openTab().logic;
    await other.wake();
    await settled();
    server.rejectNextScan("page_reading_unavailable");
    logic.reading.start(bookId);
    logic.reading.stop();
    logic.scanning.add(pagePhoto());
    await settled();
    logic.reading.changeDraft(summary);
    logic.reading.submit();
    await logic.reading.flush();
    logic.view.showBooks();
    logic.reading.start(bookId);
    await logic.reading.flush();

    await other.storageChanged(recordKey);
    await settled();

    // The photo took the second identifier.
    expect(other.reading.sessions.value.map(({ id }) => id)).toEqual([first, fakeUuid(3)]);
  });

  test("DEVICE-005 a photo whose answer comes after a sign-out stays, and is sent under the next sign-in", async () => {
    const { server, photoStore, openTab } = tabs();
    const { logic, scheduler } = openTab();
    await logic.wake();
    logic.reading.start(bookId);
    logic.reading.stop();
    await logic.reading.flush();
    server.loseReadingSession(first);
    server.pause();
    logic.scanning.add(pagePhoto());
    await settled();
    void logic.signIn.signOut();
    logic.signIn.expire();
    server.resume();
    await settled();
    expect(photoStore.records.size).toBe(1);

    await logic.signIn.signIn(asBookworm);
    await settled();
    for (let round = 0; round < 3; round += 1) {
      scheduler.runNext();
      await settled();
    }

    expect(logic.scanning.photos.value).toMatchObject([{ message: "pageRead" }]);
  });

  test("DEVICE-006 many photos of a lost reading session delay it no longer than one", async () => {
    const { server, openTab } = tabs();
    const { logic, scheduler } = openTab();
    await logic.wake();
    logic.reading.start(bookId);
    logic.reading.stop();
    await logic.reading.flush();
    server.loseReadingSession(first);

    for (let photo = 0; photo < 8; photo += 1) {
      logic.scanning.add(pagePhoto());
    }
    await settled();

    expect(scheduler.delays()).toEqual([1_000]);
  });
});

test("SCREEN-027 a reading session that waits for a check of the sign-in is listed once the check fails", async () => {
  const { server, clock, logic } = await deviceOfBookworm();
  server.goDown();
  await logic.storageChanged(null);
  readAndSummarize(logic, clock, "A fox outwits a crow.");
  logic.view.showBooks();

  expect(logic.view.screen.value).toBe("books");
  expect(logic.unsaved.sessions.value).toMatchObject([{ id: first, reason: "unsavedUnreachable" }]);
});

describe("a record of an earlier build of the app", () => {
  const earlier = JSON.stringify({
    version: 1,
    accountId: bookworm.id,
    readingSession: { kind: "reading", id: first, bookId, startedAt: CLOCK_START },
    outbox: [{ kind: "start", readingSessionId: first, bookId, startedAt: CLOCK_START }],
    rejections: [],
    changedAt: 1,
  });

  test("DEVICE-001 the running reading session goes on, and the earlier record goes", async () => {
    const { server, storage, clock, open } = device();
    server.holdSignIn(bookworm);
    storage.setItem(earlierKey, earlier);
    clock.advance(20 * minutes);

    const { logic } = open();
    await logic.wake();
    logic.reading.tick();

    expect(logic.view.elapsed.value).toBe("20:00");
    expect(received(server)).toEqual([`bookworm start ${first}`]);
    expect(storage.getItem(earlierKey)).toBeNull();
    expect(storage.getItem(recordKey)).not.toBeNull();
  });

  test("DEVICE-001 what a tab of the earlier build stores is taken over at once", async () => {
    const { storage, logic } = await deviceOfBookworm();
    storage.setItem(earlierKey, earlier);

    await logic.storageChanged(earlierKey);

    expect(logic.view.screen.value).toBe("reading");
  });

  test("DEVICE-001 a tab whose storage refused a change takes it over beside that change, and loses neither", async () => {
    takeFaults();
    const { server, storage, clock, open } = device();
    server.holdSignIn(bookworm);
    server.goDown();
    const refusing = tabStorage(storage);
    const { logic } = open(refusing);
    await logic.signIn.check();
    server.comeUp();
    await logic.wake();
    server.goDown();
    refusing.refusing = true;
    clock.advance(minutes);
    logic.reading.start(bookId);
    refusing.refusing = false;
    const other = { ...(JSON.parse(earlier) as object), changedAt: 2 };
    storage.setItem(earlierKey, JSON.stringify(other).replaceAll(first, fakeUuid(9)));

    await logic.storageChanged(earlierKey);
    logic.reading.stop();

    const stored = storage.getItem(recordKey) ?? "";
    expect(stored).toContain(fakeUuid(9));
    expect(stored).toContain(first);
    takeFaults();
  });

  test("FAULT-001 one that cannot be read is set aside", async () => {
    takeFaults();
    const { server, storage, open } = device();
    server.holdSignIn(bookworm);
    storage.setItem(earlierKey, "{");

    await open().logic.wake();

    expect(storage.getItem(`${earlierKey}.unreadable`)).toBe("{");
    expect(storage.getItem(earlierKey)).toBeNull();
    expect(takeFaults()).toHaveLength(1);
  });

  test("DEVICE-001 a storage that refuses writes keeps the earlier record", async () => {
    takeFaults();
    const { server, storage, open } = device();
    server.holdSignIn(bookworm);
    storage.setItem(earlierKey, earlier);
    storage.refuseWrites();

    const { logic } = open();
    await logic.wake();

    expect(logic.view.screen.value).toBe("reading");
    expect(storage.getItem(earlierKey)).toBe(earlier);
    takeFaults();
  });
});

describe("what the browser app reads from the core server", () => {
  test("the books are asked for when the core server has confirmed the sign-in", async () => {
    const { logic } = await deviceOfBookworm();
    await settled();

    expect(logic.books.list.value).toEqual([fox]);
  });

  test("books that wait for a retry are asked for when the app wakes", async () => {
    const { server, open } = device();
    server.holdSignIn(bookworm);
    const { logic } = open();
    server.pause();
    const waking = logic.wake();
    server.resume();
    server.goDown();
    await waking;
    await settled();
    expect(logic.books.notice.value).toBe("booksUnreachable");

    server.comeUp();
    await logic.wake();

    expect(logic.books.list.value).toEqual([fox]);
  });

  test("a request for the books that is answered 'not signed in' ends the sign-in", async () => {
    const { server, logic } = await deviceOfBookworm();
    await settled();
    server.endSignIn();

    await logic.books.form.submit();

    expect(logic.signIn.state.value).toEqual({ kind: "signedOut" });
  });

  test("the score is asked for once the core server has confirmed the summary", async () => {
    const { server, clock, logic } = await deviceOfBookworm();
    server.goDown();
    readAndSummarize(logic, clock, "A fox outwits a crow.");
    await logic.reading.flush();
    expect(logic.quiz.state.value).toBe("none");

    server.comeUp();
    await logic.wake();
    await settled();

    expect(logic.quiz.score.value?.line).toEqual(withoutPhotos);
  });

  test("questions that the assessment worker has not made are asked for again when the app wakes", async () => {
    const { server, clock, logic } = await deviceOfBookworm();
    server.withholdAssessments();
    await readPageAndSummarize(logic, clock, "A fox outwits a crow.");
    await logic.reading.flush();
    await settled();
    expect(logic.quiz.state.value).toBe("awaited");

    server.assess();
    await logic.wake();
    await settled();

    expect(logic.quiz.state.value).toBe("open");
  });

  test("the score is asked for again after a restart", async () => {
    const { clock, logic, open } = await deviceOfBookworm();
    readAndSummarize(logic, clock, "A fox outwits a crow.");
    await logic.reading.flush();

    const restarted = open().logic;
    expect(restarted.quiz.state.value).toBe("none");
    await restarted.wake();
    await settled();

    expect(restarted.quiz.score.value?.line).toEqual(withoutPhotos);
  });

  test("a request for the questions that is answered 'not signed in' ends the sign-in", async () => {
    const { server, clock, logic } = await deviceOfBookworm();
    server.withholdAssessments();
    await readPageAndSummarize(logic, clock, "A fox outwits a crow.");
    await logic.reading.flush();
    await settled();
    server.endSignIn();

    await logic.quiz.wake();

    expect(logic.signIn.state.value).toEqual({ kind: "signedOut" });
    expect(logic.quiz.state.value).toBe("none");
  });

  test("a book that a reader starts is the current book, also after a restart", async () => {
    const { logic, open } = await deviceOfBookworm();
    await settled();
    logic.books.form.changeTitle("The Owl and the Pussycat");
    await logic.books.form.submit();
    expect(logic.books.current.value?.title).toBe("The Owl and the Pussycat");

    logic.reading.start(bookId);
    expect(logic.books.current.value).toEqual(fox);

    const restarted = open().logic;
    await restarted.wake();
    await settled();
    expect(restarted.books.current.value).toEqual(fox);
  });
});
