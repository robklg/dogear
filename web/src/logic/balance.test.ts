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
    made.asked.mockResolvedValue({ kind: "confirmed", data: 1 });
    const app = await made.open();

    expect(app.logic.balance.line.value).toEqual({ message: "balanceOne", values: { count: "1" } });
  });

  test("it is asked for on each opening of the books screen, and on no other", async () => {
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

    made.asked.mockResolvedValue({ kind: "confirmed", data: 7 });
    await app.logic.wake();
    await settled();
    expect(app.logic.balance.line.value?.values).toEqual({ count: "7" });
  });
});

describe("DEVICE-017 the balance is kept on the device", () => {
  async function kept(made: Device): Promise<void> {
    made.asked.mockResolvedValue({ kind: "confirmed", data: 240 });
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
    made.asked.mockResolvedValue({ kind: "confirmed", data: 12 });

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
            resolve({ kind: "confirmed", data: 99 });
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
