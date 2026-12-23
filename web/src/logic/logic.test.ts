import { describe, expect, test } from "vitest";

import {
  CLOCK_START,
  fakeClock,
  fakeCoreServer,
  fakeCovers, fakePhotoScaler, fakePhotoStore,
  fakeHistory,
  fakeScheduler,
  fakeStorage,
  fakeUuidSource,
  PASSWORD,
  SCORE,
  fakeBookId,
  fakeUuid,
  pagePhoto,
  settled,
  type FakeClock,
  type FakeHistory,
  type FakeCoreServer,
  type FakeScheduler,
  type FakeStorage,
} from "../test/fakes";
import { locale } from "../messages";
import { takeFaults } from "./faults";
import { createLogic, type Account, type KeyValueStorage, type Logic } from ".";
import { knownLanguage } from "../mock/language";

const bookworm: Account = { id: "00000000-0000-4000-8000-00000000000a", name: "bookworm", role: "reader", bookLanguages: [] };
const storyteller: Account = {
  id: "00000000-0000-4000-8000-00000000000c",
  name: "storyteller",
  role: "reader",
  bookLanguages: [],
};
const asBookworm = { name: bookworm.name, password: PASSWORD };
const asStoryteller = { name: storyteller.name, password: PASSWORD };
const bookId = "00000000-0000-4000-8000-00000000000b";
const fox = { id: bookId, title: "The Fox and the Crow", language: knownLanguage("en"), pageCount: 48, hasCover: false };
const recordKey = `dogear.reading.${bookworm.id}`;
const first = fakeUuid(1);
const second = fakeUuid(2);
const minutes = 60_000;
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
  /** Open the browser app on the device: a first visit, a reload after a crash, or a second tab. */
  readonly open: (tabStorage?: KeyValueStorage) => OpenApp;
}

function device(): Device {
  const server = fakeCoreServer([bookworm, storyteller], [fox]);
  const storage = fakeStorage();
  const clock = fakeClock();
  const newId = fakeUuidSource();
  return {
    server,
    storage,
    clock,
    open: (tabStorage = storage) => {
      const scheduler = fakeScheduler();
      const history = fakeHistory("/");
      const logic = createLogic({
        api: server,
        covers: fakeCovers,
        photos: fakePhotoScaler(),
        photoStore: fakePhotoStore(),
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
async function deviceOfBookworm(): Promise<Device & OpenApp> {
  const made = device();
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

  test("a stored rejection that cannot be read is dropped, and the rest of the record stays", async () => {
    const { server, storage, clock, logic, open } = await deviceOfBookworm();
    logic.reading.start(bookId);
    clock.advance(20 * minutes);
    server.rejectNext("stop", "reading_session_not_reading");
    logic.reading.stop();
    await logic.reading.flush();
    expect(logic.reading.rejections.value).toHaveLength(1);
    server.goDown();
    logic.reading.changeDraft("A fox outwits a crow.");
    logic.reading.submit();
    storage.setItem(
      recordKey,
      (storage.getItem(recordKey) ?? "").replace("reading_session_not_reading", "reading_session_gone"),
    );

    const restarted = open().logic;

    expect(restarted.reading.session.value).toMatchObject({
      kind: "submitted",
      summary: "A fox outwits a crow.",
    });
    expect(restarted.reading.pendingWrites.value).toEqual([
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
      storedWhenShown.push((storage.getItem(recordKey) ?? "").includes(`"kind":"${session.kind}"`));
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
        content: { bookId, startedAt: CLOCK_START },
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
      { bookId, startedAt: CLOCK_START },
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
    expect(rejection).toMatchObject({ code: "summary_too_long", write: { kind: "summary" } });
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
    server.rejectNext("start", "book_unknown");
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

  test("the app checks the sign-in when another tab signed another account in", async () => {
    const { server, storage, logic } = await deviceOfBookworm();
    await settled();
    logic.books.form.changeTitle("The Tortoise and the Hare");
    storage.setItem("dogear.account", JSON.stringify(storyteller));
    server.holdSignIn(storyteller);
    server.pause();

    const changed = logic.storageChanged("dogear.account");

    expect(logic.view.screen.value).toBe("checkingSignIn");
    server.resume();
    await changed;
    expect(logic.view.screen.value).toBe("books");
    expect(logic.books.form.title.value).toBe("");
  });

  test("a rejected start brings the reader back to the books, with the rejection", async () => {
    const { server, logic } = await deviceOfBookworm();
    server.rejectNext("start", "book_unknown");

    logic.reading.start(bookId);
    expect(logic.view.screen.value).toBe("reading");
    await logic.reading.flush();

    expect(logic.view.screen.value).toBe("books");
    expect(logic.reading.rejections.value).toMatchObject([{ code: "book_unknown" }]);
  });

  test("a reading session whose start was rejected after the reader stopped is unknown to the core server", async () => {
    const { server, clock, logic } = await deviceOfBookworm();
    server.goDown();
    readAndSummarize(logic, clock, "A fox outwits a crow.");
    await logic.reading.flush();
    expect(logic.view.summarySaved.value).toBe(true);
    server.comeUp();
    server.rejectNext("start", "book_unknown");

    await logic.wake();
    await settled();

    expect(logic.reading.rejections.value.map((rejection) => [rejection.write.kind, rejection.code])).toEqual([
      ["start", "book_unknown"],
      ["stop", "reading_session_unknown"],
      ["summary", "reading_session_unknown"],
    ]);
    expect(logic.view.screen.value).toBe("submitted");
    expect(logic.view.summarySaved.value).toBe(false);
    expect(logic.assessment.state.value).toEqual({ kind: "absent" });
  });

  test("the check of the sign-in says so when the core server does not answer", async () => {
    const { server, open } = device();
    server.goDown();
    const { logic } = open();
    expect(logic.view.checkingNotice.value).toBe("serverChecking");

    await logic.wake();

    expect(logic.view.checkingNotice.value).toBe("serverUnreachable");
  });

  test("writes that wait are told as saved on the device", async () => {
    const { server, logic } = await deviceOfBookworm();
    expect(logic.view.unsentNotice.value).toBeNull();
    server.goDown();

    logic.reading.start(bookId);
    await logic.reading.flush();

    expect(logic.view.unsentNotice.value).toBe("unsentNotice");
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

  test("the assessment is asked for once the core server has confirmed the summary", async () => {
    const { server, clock, logic } = await deviceOfBookworm();
    server.goDown();
    readAndSummarize(logic, clock, "A fox outwits a crow.");
    await logic.reading.flush();
    expect(logic.assessment.state.value).toEqual({ kind: "none" });

    server.comeUp();
    await logic.wake();
    await settled();

    expect(logic.assessment.state.value).toEqual({ kind: "arrived", score: SCORE });
  });

  test("an assessment that the assessment worker has not given is asked for again when the app wakes", async () => {
    const { server, clock, logic } = await deviceOfBookworm();
    server.withholdAssessments();
    readAndSummarize(logic, clock, "A fox outwits a crow.");
    await logic.reading.flush();
    await settled();
    expect(logic.assessment.state.value).toEqual({ kind: "awaited" });

    server.assess();
    await logic.wake();

    expect(logic.assessment.state.value).toEqual({ kind: "arrived", score: SCORE });
  });

  test("the assessment is asked for again after a restart", async () => {
    const { clock, logic, open } = await deviceOfBookworm();
    readAndSummarize(logic, clock, "A fox outwits a crow.");
    await logic.reading.flush();

    const restarted = open().logic;
    expect(restarted.assessment.state.value).toEqual({ kind: "none" });
    await restarted.wake();
    await settled();

    expect(restarted.assessment.state.value).toEqual({ kind: "arrived", score: SCORE });
  });

  test("a request for the assessment that is answered 'not signed in' ends the sign-in", async () => {
    const { server, clock, logic } = await deviceOfBookworm();
    server.withholdAssessments();
    readAndSummarize(logic, clock, "A fox outwits a crow.");
    await logic.reading.flush();
    await settled();
    server.endSignIn();

    await logic.assessment.wake();

    expect(logic.signIn.state.value).toEqual({ kind: "signedOut" });
    expect(logic.assessment.state.value).toEqual({ kind: "none" });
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
