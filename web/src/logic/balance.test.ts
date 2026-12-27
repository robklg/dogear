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
  fakeUuidSource,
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
const parent: Account = { ...bookworm, id: "00000000-0000-4000-8000-00000000000d", name: "parent", role: "parent" };
const fox: Book = { id: fakeBookId(1), title: "The Fox and the Crow", language: knownLanguage("en"), hasCover: false };
const minutes = 60_000;
const key = `dogear.balance.${bookworm.id}`;

function device(account: Account = bookworm) {
  const server = fakeCoreServer([account, storyteller], [fox]);
  server.holdSignIn(account);
  server.completeSummaries();
  const asked = vi.spyOn(server, "getBalance");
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
      const history = fakeHistory("/");
      const logic = createLogic({
        api: server,
        covers: fakeCovers,
        coverPixels: fakeCoverPixels(),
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
      return { logic, scheduler, history };
    },
  };
}

type Device = ReturnType<typeof device>;
type Opened = Awaited<ReturnType<Device["open"]>>;

test("SCREEN-060 a balance that another answer told takes over, with the streak, also on the device", async () => {
  const made = device();
  made.asked.mockResolvedValue({
    kind: "confirmed",
    data: { points: 240, streak: { days: 2, lastDay: "2026-03-14" } },
  });
  const { logic } = await made.open();

  logic.balance.tell(40);

  expect(logic.balance.line.value).toEqual({ message: "balanceMany", values: { count: "40" } });
  expect(logic.balance.streak.value).not.toBeNull();
  expect(made.storage.getItem(key)).toBe("40");

  logic.balance.tell(0);
  expect(logic.balance.line.value).toBeNull();
});

/** Read for twenty minutes and hand in a summary: 40 points for the time and 15 for the summary. */
async function handIn(made: Device, { logic }: Opened): Promise<void> {
  logic.books.choose(fox.id);
  logic.unfinished.open();
  logic.bookmarks.start();
  made.clock.advance(20 * minutes);
  logic.reading.stop();
  await settled();
  logic.reading.markScanned(true);
  logic.reading.changeDraft("A fox outwits a crow.");
  logic.reading.submit();
  await settled();
}

async function backToBooks({ logic, history }: Opened): Promise<void> {
  logic.view.showBooks();
  await history.moved();
  await settled();
}

describe("SCREEN-060 the balance on the books screen", () => {
  test("nothing shows while it is zero, and it shows once something is earned", async () => {
    const made = device();
    const app = await made.open();
    expect(app.logic.balance.line.value).toBeNull();

    await handIn(made, app);
    await backToBooks(app);

    expect(app.logic.balance.line.value).toEqual({ message: "balanceMany", values: { count: "55" } });
  });

  test("one has its own sentence, and a parent sees their own", async () => {
    const made = device(parent);
    made.asked.mockResolvedValue({ kind: "confirmed", data: { points: 1 } });
    const app = await made.open();

    expect(app.logic.balance.line.value).toEqual({ message: "balanceOne", values: { count: "1" } });
  });

  test("it is asked for on each opening of the books screen, and not on the book screen", async () => {
    const made = device();
    const app = await made.open();
    const atStart = made.asked.mock.calls.length;
    expect(atStart).toBeGreaterThan(0);

    app.logic.books.choose(fox.id);
    app.logic.unfinished.open();
    await app.history.moved();
    await settled();
    await app.logic.wake();
    expect(made.asked).toHaveBeenCalledTimes(atStart);

    app.logic.navigation.home();
    await app.history.moved();
    await settled();
    expect(made.asked).toHaveBeenCalledTimes(atStart + 1);
  });

  test("it is asked for again once a hand-in is answered while the books screen is shown", async () => {
    const made = device();
    const app = await made.open();
    made.server.goDown();
    await handIn(made, app);
    await backToBooks(app);
    expect(app.logic.balance.line.value).toBeNull();

    made.server.comeUp();
    await app.logic.reading.wake();
    await settled();

    expect(app.logic.balance.line.value).toEqual({ message: "balanceMany", values: { count: "55" } });
  });

  test("an unanswered request is repeated, and wake asks at once", async () => {
    const made = device();
    made.asked.mockResolvedValueOnce({ kind: "unreachable" });
    made.asked.mockResolvedValueOnce({ kind: "unreachable" });
    const app = await made.open();
    const before = made.asked.mock.calls.length;

    app.scheduler.runNext();
    await settled();
    expect(made.asked.mock.calls.length).toBeGreaterThan(before);

    made.asked.mockResolvedValue({ kind: "confirmed", data: { points: 7 } });
    await app.logic.wake();
    await settled();
    expect(app.logic.balance.line.value?.values).toEqual({ count: "7" });
  });
});

describe("DEVICE-017 the balance is kept on the device", () => {
  async function kept(made: Device): Promise<void> {
    made.asked.mockResolvedValue({ kind: "confirmed", data: { points: 240 } });
    const app = await made.open();
    expect(app.logic.balance.line.value?.values).toEqual({ count: "240" });
    // Every later request goes unanswered, unless a test says otherwise.
    made.asked.mockResolvedValue({ kind: "unreachable" });
  }

  test("it shows at the start without a connection", async () => {
    const made = device();
    await kept(made);
    made.server.goDown();

    const app = await made.open();

    expect(app.logic.balance.line.value?.values).toEqual({ count: "240" });
  });

  test("a lower balance of the core server replaces the kept one", async () => {
    const made = device();
    await kept(made);
    made.asked.mockResolvedValue({ kind: "confirmed", data: { points: 12 } });

    const app = await made.open();

    expect(app.logic.balance.line.value?.values).toEqual({ count: "12" });
    expect(made.storage.getItem(key)).toBe("12");
  });

  test("a sign-out removes it, and another account does not see it", async () => {
    const made = device();
    await kept(made);
    const app = await made.open();

    await app.logic.signOut.signOut();
    await settled();

    expect(made.storage.getItem(key)).toBeNull();
    app.logic.signInForm.changeName(storyteller.name);
    app.logic.signInForm.changePassword(PASSWORD);
    await app.logic.signInForm.submit();
    await settled();
    expect(app.logic.balance.line.value).toBeNull();
  });

  test("an answer after the sign-out keeps nothing", async () => {
    const made = device();
    const app = await made.open();
    let answer = (): void => undefined;
    made.asked.mockImplementation(
      async () =>
        new Promise((resolve) => {
          answer = () => {
            resolve({ kind: "confirmed", data: { points: 99 } });
          };
        }),
    );
    void app.logic.balance.wake();
    await settled();

    await app.logic.signOut.signOut();
    answer();
    await settled();

    expect(made.storage.getItem(key)).toBeNull();
  });

  test("FAULT-001 a kept value that is no number records a fault and shows nothing", async () => {
    const made = device();
    // The device knows who signed in last, so it reads their state without the core server.
    await made.open();
    made.storage.setItem(key, JSON.stringify("many"));
    made.server.goDown();
    takeFaults();

    const app = await made.open();

    expect(app.logic.balance.line.value).toBeNull();
    expect(takeFaults()).toContainEqual(expect.objectContaining({ kind: "unreadableStoredValue" }));
  });
});

const day = 24 * 60 * minutes;
const streakKey = `dogear.streak.${bookworm.id}`;
// The clock of the tests starts on 14 March.
const threeDays = { days: 3, lastDay: "2026-03-13" };
const threeDaysLine = { message: "streakMany", values: { count: "3" } };

/** The core server answers this once, and then nothing. */
async function answeredOnce(made: Device, streak: { readonly days: number; readonly lastDay: string }): Promise<Opened> {
  made.asked.mockResolvedValue({ kind: "confirmed", data: { points: 240, streak } });
  const app = await made.open();
  made.asked.mockResolvedValue({ kind: "unreachable" });
  return app;
}

describe("STREAK-002 the streak that the app shows", () => {
  test("a kept streak that ended yesterday shows without a connection, and two days later it does not", async () => {
    const made = device();
    await answeredOnce(made, threeDays);
    made.server.goDown();

    expect((await made.open()).logic.balance.streak.value).toEqual(threeDaysLine);
    made.clock.advance(day);
    const later = await made.open();

    expect(later.logic.balance.streak.value).toBeNull();
    expect(later.logic.balance.line.value?.values).toEqual({ count: "240" });
  });

  test("an app that is open over two midnights shows it no more after wake", async () => {
    const made = device();
    const app = await answeredOnce(made, { days: 3, lastDay: "2026-03-14" });

    made.clock.advance(day);
    await app.logic.wake();
    await settled();
    expect(app.logic.balance.streak.value).toEqual(threeDaysLine);
    made.clock.advance(day);
    await app.logic.wake();
    await settled();

    expect(app.logic.balance.streak.value).toBeNull();
  });
});

describe("SCREEN-061 the streak on the books screen", () => {
  test("without a streak nothing shows", async () => {
    const made = device();
    made.asked.mockResolvedValue({ kind: "confirmed", data: { points: 240 } });
    const app = await made.open();

    expect(app.logic.balance.streak.value).toBeNull();
  });

  test("a parent sees their own", async () => {
    const made = device(parent);
    const app = await made.open();
    await handIn(made, app);
    await backToBooks(app);

    expect(app.logic.balance.streak.value).toEqual({ message: "streakOne", values: { count: "1" } });
  });
});

describe("SCREEN-062 the streak on the screen of the submitted reading session", () => {
  test("a kept streak that ended yesterday does not show there before the day counts", async () => {
    const made = device();
    const app = await answeredOnce(made, threeDays);

    await handIn(made, app);

    expect(app.logic.view.screen.value).toBe("submitted");
    expect(app.logic.balance.streak.value).toEqual(threeDaysLine);
    expect(app.logic.balance.streakOfSession.value).toBeNull();
  });

  test("a reading session of a day that is not the last day of the streak shows none", async () => {
    const made = device();
    const app = await made.open();
    await handIn(made, app);
    expect(app.logic.balance.streakOfSession.value).toEqual({ message: "streakOne", values: { count: "1" } });

    made.asked.mockResolvedValue({ kind: "confirmed", data: { points: 55, streak: { days: 1, lastDay: "2026-03-15" } } });
    await app.logic.balance.refresh();
    await settled();

    expect(app.logic.balance.streakOfSession.value).toBeNull();
  });
});

describe("SCREEN-062 when the balance is asked for", () => {
  test("on each opening of the submitted screen", async () => {
    const made = device();
    const app = await made.open();
    await handIn(made, app);
    const before = made.asked.mock.calls.length;

    app.logic.view.showQuestions();
    await app.history.moved();
    await settled();
    expect(app.logic.view.screen.value).toBe("questions");
    expect(made.asked).toHaveBeenCalledTimes(before);
    app.logic.navigation.back();
    await app.history.moved();
    await settled();

    expect(app.logic.view.screen.value).toBe("submitted");
    expect(made.asked).toHaveBeenCalledTimes(before + 1);
  });

  test("once more on the step from the submitted screen directly to the books screen", async () => {
    const made = device();
    const app = await made.open();
    await handIn(made, app);
    expect(app.logic.view.screen.value).toBe("submitted");
    const before = made.asked.mock.calls.length;
    const screens: string[] = [];
    app.logic.view.screen.subscribe((screen) => screens.push(screen));

    await backToBooks(app);

    expect(screens).toEqual(["submitted", "books"]);
    expect(made.asked).toHaveBeenCalledTimes(before + 1);
  });

  test("after a hand-in that is answered late, and after a stated time", async () => {
    const made = device();
    const app = await made.open();
    made.server.goDown();
    await handIn(made, app);
    expect(app.logic.view.screen.value).toBe("submitted");
    let before = made.asked.mock.calls.length;

    made.server.comeUp();
    await app.logic.reading.wake();
    await settled();
    expect(made.asked.mock.calls.length).toBeGreaterThan(before);

    before = made.asked.mock.calls.length;
    app.logic.reading.stateTime(app.logic.reading.sessions.value[0]?.id ?? "", 10);
    await settled();
    expect(made.asked.mock.calls.length).toBeGreaterThan(before);
  });

  test("after a message that the pages are complete that is answered late", async () => {
    const made = device();
    const unanswered = vi.spyOn(made.server, "requestAssessment").mockResolvedValue({ kind: "unreachable" });
    const app = await made.open();
    await handIn(made, app);
    expect(app.logic.reading.pendingWrites.value.map((write) => write.kind)).toEqual(["pagesComplete"]);
    const before = made.asked.mock.calls.length;

    unanswered.mockRestore();
    await app.logic.reading.flush();
    await settled();

    expect(app.logic.view.screen.value).toBe("submitted");
    expect(made.asked.mock.calls.length).toBeGreaterThan(before);
  });

  test("not while reading", async () => {
    const made = device();
    const app = await made.open();
    app.logic.books.choose(fox.id);
    app.logic.unfinished.open();
    await app.history.moved();
    await settled();
    const before = made.asked.mock.calls.length;

    app.logic.bookmarks.start();
    await settled();
    await app.logic.wake();

    expect(app.logic.view.screen.value).toBe("reading");
    expect(made.asked).toHaveBeenCalledTimes(before);
  });
});

describe("DEVICE-017 the streak is kept on the device", () => {
  const streak = { days: 3, lastDay: "2026-03-13" };

  test("it is kept beside the balance, which stays a plain number", async () => {
    const made = device();
    await answeredOnce(made, streak);

    expect(made.storage.getItem(key)).toBe("240");
    expect(JSON.parse(made.storage.getItem(streakKey) ?? "null")).toEqual(streak);
  });

  test("a device that holds only the number shows the balance and no streak, without a fault", async () => {
    const made = device();
    await made.open();
    made.storage.setItem(key, "240");
    made.storage.removeItem(streakKey);
    made.server.goDown();
    takeFaults();

    const app = await made.open();

    expect(app.logic.balance.line.value?.values).toEqual({ count: "240" });
    expect(app.logic.balance.streak.value).toBeNull();
    expect(takeFaults()).toEqual([]);
  });

  test("an answer without a streak removes the kept one", async () => {
    const made = device();
    await answeredOnce(made, streak);
    made.asked.mockResolvedValue({ kind: "confirmed", data: { points: 240 } });

    const app = await made.open();

    expect(app.logic.balance.streak.value).toBeNull();
    expect(made.storage.getItem(streakKey)).toBeNull();
  });

  test("a sign-out removes both, and another account sees neither", async () => {
    const made = device();
    await answeredOnce(made, streak);
    const app = await made.open();

    await app.logic.signOut.signOut();
    await settled();

    expect(made.storage.getItem(key)).toBeNull();
    expect(made.storage.getItem(streakKey)).toBeNull();
    app.logic.signInForm.changeName(storyteller.name);
    app.logic.signInForm.changePassword(PASSWORD);
    await app.logic.signInForm.submit();
    await settled();
    expect(app.logic.balance.line.value).toBeNull();
    expect(app.logic.balance.streak.value).toBeNull();
  });

  test.each([
    ["a number of days of 0", { days: 0, lastDay: "2026-03-13" }],
    ["a number of days that is not whole", { days: 1.5, lastDay: "2026-03-13" }],
    ["a last day that is no date", { days: 3, lastDay: "yesterday" }],
    ["a last day that is no day of the calendar", { days: 3, lastDay: "2026-02-30" }],
    ["no object", 3],
  ])("FAULT-001 a kept streak with %s records a fault, and the balance still shows", async (_, value) => {
    const made = device();
    await made.open();
    made.storage.setItem(key, "240");
    made.storage.setItem(streakKey, JSON.stringify(value));
    made.server.goDown();
    takeFaults();

    const app = await made.open();

    expect(app.logic.balance.line.value?.values).toEqual({ count: "240" });
    expect(app.logic.balance.streak.value).toBeNull();
    expect(takeFaults()).toContainEqual({ kind: "unreadableStoredValue", value: "streak" });
  });
});
