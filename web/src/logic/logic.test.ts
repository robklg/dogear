import { describe, expect, test } from "vitest";

import {
  CLOCK_START,
  fakeClock,
  fakeCoreServer,
  fakeScheduler,
  fakeStorage,
  fakeUuidSource,
  PASSWORD,
  fakeUuid,
  settled,
  type FakeClock,
  type FakeCoreServer,
  type FakeScheduler,
  type FakeStorage,
} from "../test/fakes";
import { createLogic, type Account, type Logic } from ".";

const bookworm: Account = { id: "00000000-0000-4000-8000-00000000000a", name: "bookworm", role: "reader" };
const storyteller: Account = {
  id: "00000000-0000-4000-8000-00000000000c",
  name: "storyteller",
  role: "reader",
};
const asBookworm = { name: bookworm.name, password: PASSWORD };
const asStoryteller = { name: storyteller.name, password: PASSWORD };
const bookId = "00000000-0000-4000-8000-00000000000b";
const recordKey = `dogear.reading.${bookworm.id}`;
const first = fakeUuid(1);
const second = fakeUuid(2);
const minutes = 60_000;
const afterTwentyMinutes = "2026-03-14T16:20:00.000Z";
const afterTwentyFiveMinutes = "2026-03-14T16:25:00.000Z";

interface OpenApp {
  readonly logic: Logic;
  readonly scheduler: FakeScheduler;
}

interface Device {
  readonly server: FakeCoreServer;
  readonly storage: FakeStorage;
  readonly clock: FakeClock;
  /** Open the browser app on the device: a first visit, a reload after a crash, or a second tab. */
  readonly open: () => OpenApp;
}

function device(): Device {
  const server = fakeCoreServer([bookworm, storyteller]);
  const storage = fakeStorage();
  const clock = fakeClock();
  const newId = fakeUuidSource();
  return {
    server,
    storage,
    clock,
    open: () => {
      const scheduler = fakeScheduler();
      return { logic: createLogic({ api: server, storage, clock, scheduler, newId }), scheduler };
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
  ])("a stored record that %s is absent, and its text is kept under a second key", async (_name, text) => {
    const { storage, open } = device();
    storage.setItem(recordKey, text);
    const { logic } = open();

    await logic.signIn.signIn(asBookworm);
    expect(logic.reading.session.value).toEqual({ kind: "none" });
    expect(logic.reading.canStart.value).toBe(true);

    logic.reading.start(bookId);
    expect(storage.getItem(recordKey)).not.toBe(text);
    expect(storage.getItem(`${recordKey}.unreadable`)).toBe(text);
  });

  test("a stored rejection that cannot be read is dropped, and the rest of the record stays", async () => {
    const { server, storage, clock, logic, open } = await deviceOfBookworm();
    server.rejectNext("start", "book_unknown");
    logic.reading.start(bookId);
    await logic.reading.flush();
    server.goDown();
    clock.advance(20 * minutes);
    logic.reading.stop();
    logic.reading.changeDraft("A fox outwits a crow.");
    storage.setItem(recordKey, (storage.getItem(recordKey) ?? "").replace("book_unknown", "book_gone"));

    const restarted = open().logic;

    expect(restarted.reading.session.value).toMatchObject({
      kind: "awaitingSummary",
      draft: "A fox outwits a crow.",
    });
    expect(restarted.reading.pendingWrites.value).toEqual([
      { kind: "stop", readingSessionId: first, stoppedAt: afterTwentyMinutes },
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
  });

  test("a storage that refuses writes does not stop a reading session", async () => {
    const { server, storage, logic } = await deviceOfBookworm();
    storage.refuseWrites();

    logic.reading.start(bookId);
    await logic.reading.flush();

    expect(logic.reading.session.value).toHaveProperty("kind", "reading");
    expect(received(server)).toEqual([`bookworm start ${first}`]);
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
  });
});
