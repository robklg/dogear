// A pause and reading on, through the whole logic on the fake core server.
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
  settled,
} from "../test/fakes";
import { createLogic, type Account, type Book } from ".";

const bookworm: Account = { id: "00000000-0000-4000-8000-00000000000a", name: "bookworm", role: "reader", bookLanguages: [], tier: "navigator", goals: ["comprehension"] };
const fox: Book = { id: fakeBookId(1), title: "The Fox and the Crow", language: knownLanguage("en"), hasCover: false };
const first = fakeUuid(1);
const minutes = 60_000;
const day = 24 * 60 * minutes;

function device() {
  const scheduler = fakeScheduler();
  const server = fakeCoreServer([bookworm], [fox]);
  server.holdSignIn(bookworm);
  const storage = fakeStorage();
  const photoStore = fakePhotoStore();
  const clock = fakeClock();
  const newId = fakeUuidSource();
  return {
    server,
    clock,
    /** Let the pauses before repeated requests pass. */
    waitOut: async () => {
      for (let round = 0; round < 10 && scheduler.delays().length > 0; round += 1) {
        scheduler.runNext();
        await settled();
      }
    },
    open: async () => {
      const history = fakeHistory("/");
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
      return logic;
    },
  };
}

type Device = ReturnType<typeof device>;
type Logic = Awaited<ReturnType<Device["open"]>>;

async function read(app: Logic, made: Device, length: number): Promise<void> {
  app.bookmarks.start();
  made.clock.advance(length * minutes);
  await settled();
}

async function pauseFor(app: Logic, made: Device, length: number): Promise<void> {
  app.reading.pause();
  made.clock.advance(length * minutes);
  await settled();
}

async function readOn(app: Logic, made: Device, length: number): Promise<void> {
  app.reading.readOn();
  made.clock.advance(length * minutes);
  app.reading.tick();
  await settled();
}

const kinds = ({ server }: Device): string[] => server.received.map(({ kind }) => kind);

describe("a pause", () => {
  test("SCREEN-092 the reading session stays on the reading screen, and its time stands", async () => {
    const made = device();
    const app = await made.open();
    await read(app, made, 10);

    await pauseFor(app, made, 60);
    app.reading.tick();

    expect(app.view.screen.value).toBe("reading");
    expect(app.reading.session.value.kind).toBe("paused");
    expect(app.view.elapsed.value).toBe("10:00");
    expect(app.reading.canPause.value).toBe(false);
    expect(app.reading.canReadOn.value).toBe(true);

    await readOn(app, made, 5);
    expect(app.view.elapsed.value).toBe("15:00");
    expect(app.reading.canPause.value).toBe(true);
    expect(app.reading.canReadOn.value).toBe(false);
  });

  test("DEVICE-001 a pause, reading on and a stop survive a restart", async () => {
    const made = device();
    const app = await made.open();
    made.server.goDown();
    await read(app, made, 10);
    await pauseFor(app, made, 30);

    const paused = await made.open();
    expect(paused.reading.session.value.kind).toBe("paused");
    await readOn(paused, made, 5);
    paused.reading.stop();

    const stopped = await made.open();
    expect(stopped.view.screen.value).toBe("scan");
    expect(stopped.view.elapsed.value).toBe("15:00");
  });

  test("DEVICE-003 the core server gets the whole list of reading intervals, and then the hand-in", async () => {
    const made = device();
    const app = await made.open();
    await read(app, made, 10);
    await pauseFor(app, made, 30);
    await readOn(app, made, 5);
    app.reading.stop();
    await settled();
    app.reading.markScanned(true);
    app.reading.markWordsDone(true);
    app.reading.changeDraft("A fox outwits a crow.");
    app.reading.submit();
    await settled();

    expect(kinds(made).filter((kind) => ["start", "stop", "timer", "summary"].includes(kind))).toEqual([
      "start",
      // The first interval ends before there is a pause, so it goes as a stop.
      "stop",
      "timer",
      "timer",
      "summary",
    ]);
    expect(app.reading.pendingWrites.value).toEqual([]);
    expect(app.reading.rejections.value).toEqual([]);
  });

  test("DEVICE-001 of two tabs the later change holds", async () => {
    const made = device();
    const one = await made.open();
    await read(one, made, 10);
    const other = await made.open();

    await pauseFor(other, made, 5);
    one.reading.reload();

    expect(one.reading.session.value.kind).toBe("paused");
  });

  test("DEVICE-006 a timer that runs on another device lacks nothing", async () => {
    const made = device();
    const app = await made.open();
    await read(app, made, 10);
    app.reading.stop();
    await settled();
    app.view.finishLater();
    await made.server.recordTimer(first, [
      { startedAt: "2026-03-14T16:00:00.000Z", stoppedAt: "2026-03-14T16:10:00.000Z" },
      { startedAt: "2026-03-14T16:20:00.000Z" },
    ]);
    const sent = made.server.received.length;
    const asked = vi.spyOn(made.server, "getReadingSession");

    app.unfinished.show();
    await settled();
    expect(asked).not.toHaveBeenCalled();
    const answer = await made.server.getReadingSession(first);
    if (answer.kind === "confirmed") {
      app.reading.compare(first, answer.data);
    }
    await settled();

    expect(made.server.received).toHaveLength(sent);
  });

  test("DEVICE-006 a confirmed hand-in that the core server lacks is sent alone", async () => {
    const made = device();
    const app = await made.open();
    await read(app, made, 10);
    await pauseFor(app, made, 5);
    await readOn(app, made, 5);
    app.reading.stop();
    await settled();
    const before = await made.server.getReadingSession(first);
    app.reading.markScanned(true);
    app.reading.markWordsDone(true);
    app.reading.changeDraft("A fox outwits a crow.");
    app.reading.submit();
    await settled();
    const sent = made.server.received.length;

    // The answer is that of a backup from before the hand-in, with every ended interval.
    if (before.kind === "confirmed") {
      app.reading.compare(first, { ...before.data, state: "reading" });
    }
    await made.waitOut();

    expect(made.server.received.slice(sent).map(({ kind }) => kind)).toEqual(["summary"]);
  });

  test("DEVICE-006 reading on repairs nothing that the core server has", async () => {
    const made = device();
    const app = await made.open();
    await read(app, made, 10);
    await pauseFor(app, made, 5);
    await readOn(app, made, 5);
    const sent = made.server.received.length;

    // The answer is in the state reading, as photos that ask for their count would get it.
    const again = await made.open();
    again.unfinished.show();
    await settled();
    app.scanning.add(pagePhoto());
    await settled();

    expect(made.server.received).toHaveLength(sent);
    expect(app.reading.rejections.value).toEqual([]);
  });

  test.each([
    ["unknown reading session", (made: Device) => { made.server.loseReadingSession(first); }],
    ["not stopped", (made: Device) => { made.server.loseStop(first); }],
  ])("DEVICE-006 %s: the start and the whole list are sent again while the reader reads on", async (_, lose) => {
    const made = device();
    const app = await made.open();
    await read(app, made, 10);
    await pauseFor(app, made, 5);
    await readOn(app, made, 5);
    lose(made);

    app.scanning.add(pagePhoto());
    await settled();
    await made.waitOut();

    const recorded = await made.server.getReadingSession(first);
    expect(recorded).toMatchObject({ kind: "confirmed", data: { state: "reading" } });
    expect(recorded.kind === "confirmed" && recorded.data.intervals).toHaveLength(2);
    expect(app.reading.rejections.value).toEqual([]);
  });

  test("DEVICE-024 reading on keeps the photos and the draft, and the next stop shows the photos", async () => {
    const made = device();
    const app = await made.open();
    await read(app, made, 10);
    app.reading.stop();
    await settled();
    app.scanning.add(pagePhoto());
    await settled();
    app.reading.markScanned(true);
    app.reading.changeDraft("A fox outwits a crow.");

    app.reading.readOn();
    await settled();
    expect(app.view.screen.value).toBe("reading");
    app.scanning.add(pagePhoto());
    await settled();
    expect(made.server.scans).toHaveLength(2);
    app.reading.stop();
    await settled();

    expect(app.view.screen.value).toBe("scan");
    expect(app.scanning.photos.value).toHaveLength(2);
    expect(app.view.draft.value).toBe("A fox outwits a crow.");
  });

  test("DEVICE-012 a reading session that ended elsewhere while paused is forgotten", async () => {
    const made = device();
    const app = await made.open();
    await read(app, made, 10);
    await pauseFor(app, made, 5);
    await made.server.discardReadingSession(first);

    const again = await made.open();
    again.unfinished.show();
    await settled();
    await made.waitOut();

    expect(again.reading.sessions.value).toEqual([]);
  });

  test("DEVICE-012 one that ended elsewhere is kept with its text", async () => {
    const made = device();
    const app = await made.open();
    await read(app, made, 10);
    app.reading.stop();
    await settled();
    app.reading.changeDraft("A fox outwits a crow.");
    await made.server.discardReadingSession(first);

    const again = await made.open();
    again.unfinished.show();
    await settled();
    await made.waitOut();

    expect(again.reading.sessions.value).toMatchObject([{ id: first, draft: "A fox outwits a crow." }]);
  });

  test("STREAK-001 the balance is asked again once a stop or a list of reading intervals is confirmed", async () => {
    const made = device();
    const app = await made.open();
    await read(app, made, 20);
    made.server.goDown();
    app.reading.stop();
    await settled();
    app.view.finishLater();
    await settled();
    const balance = vi.spyOn(made.server, "getBalance");
    expect(balance).not.toHaveBeenCalled();

    made.server.comeUp();
    await app.reading.flush();
    await settled();
    expect(balance).toHaveBeenCalledTimes(1);

    app.unfinished.open();
    app.unfinished.readOn(first);
    app.reading.stop();
    await settled();
    app.view.finishLater();
    await settled();
    expect(balance.mock.calls.length).toBeGreaterThan(1);
  });

  test("SCREEN-029 a paused reading session can be left for later, gone on with and read on from the book", async () => {
    const made = device();
    const app = await made.open();
    await read(app, made, 10);
    await pauseFor(app, made, 5);
    app.view.finishLater();
    await settled();
    app.unfinished.open();
    expect(app.unfinished.sessions.value).toMatchObject([
      { id: first, canReadOn: true, readFor: { values: { time: "10 minutes" } } },
    ]);

    app.unfinished.goOn(first);
    expect(app.reading.session.value.kind).toBe("paused");
    app.view.finishLater();

    app.unfinished.readOn(first);
    await settled();
    expect(app.view.screen.value).toBe("reading");
    expect(app.reading.session.value.kind).toBe("reading");
    expect(app.view.elapsed.value).toBe("10:00");
  });

  test("SCREEN-029 none reads on where the timer runs on another device", async () => {
    const made = device();
    await made.server.startReadingSession(first, { bookId: fox.id, startedAt: new Date(made.clock.now()).toISOString() });
    const app = await made.open();
    app.unfinished.show();
    await settled();

    expect(app.unfinished.sessions.value).toMatchObject([{ id: first, canReadOn: false }]);
  });

  test("SCREEN-062 a reading session that began yesterday and was read on today tells the streak of today", async () => {
    const made = device();
    const app = await made.open();
    await read(app, made, 20);
    await pauseFor(app, made, day / minutes);
    await readOn(app, made, 20);
    app.reading.stop();
    await settled();
    app.reading.markScanned(true);
    app.reading.markWordsDone(true);
    app.reading.changeDraft("A fox outwits a crow.");
    app.reading.submit();
    await settled();

    expect(app.view.screen.value).toBe("submitted");
    expect(app.balance.streakOfSession.value).not.toBeNull();
  });

  test("STAT-008 the weeks are asked again after a stop, and show the day before the hand-in", async () => {
    const made = device();
    const app = await made.open();
    await read(app, made, 20);
    app.reading.stop();
    await settled();
    app.view.finishLater();
    await settled();
    app.navigation.open("statistics");
    await settled();

    const shown = app.statisticsOverTime.shown.value;
    expect(shown?.weeks.now.map(({ value }) => value)).toEqual(["1", "20 min"]);
    expect(shown?.front).toEqual([]);
    expect(shown?.others).toEqual([]);
    expect(shown?.books).toEqual([]);
    expect(shown?.averageChoices).toEqual([]);
  });

  test("SCREEN-071 the statistics are out of reach where the days read do not come", async () => {
    const made = device();
    vi.spyOn(made.server, "listDaysRead").mockResolvedValue({ kind: "unreachable" });
    const app = await made.open();

    app.navigation.open("statistics");
    await settled();

    expect(app.statisticsOverTime.shown.value).toBeNull();
    expect(app.statisticsOverTime.notice.value).toBe("statisticsOffline");
  });

  test("STREAK-001 a discard asks for the balance again, and not for the challenge", async () => {
    const made = device();
    const app = await made.open();
    await read(app, made, 20);
    app.reading.stop();
    await settled();
    app.view.finishLater();
    await settled();
    const balance = vi.spyOn(made.server, "getBalance");
    const challenge = vi.spyOn(made.server, "askChallenge");

    app.reading.discard(first);
    await settled();

    expect(balance).toHaveBeenCalled();
    expect(challenge).not.toHaveBeenCalled();
  });

  test("DEVICE-006 an answer that crossed a list of reading intervals repairs nothing", async () => {
    const made = device();
    const app = await made.open();
    await read(app, made, 10);
    await pauseFor(app, made, 5);
    await readOn(app, made, 5);
    const stale = await made.server.getReadingSession(first);
    // The core server answers a read with what it held before the second interval ended.
    vi.spyOn(made.server, "getReadingSession").mockImplementationOnce(async () => {
      app.reading.stop();
      await settled();
      return stale;
    });
    const sent = made.server.received.length;

    app.scanning.add(pagePhoto());
    await settled();
    await made.waitOut();

    expect(made.server.received.slice(sent).map(({ kind }) => kind)).toEqual(["timer"]);
  });
});
