import { signal } from "@preact/signals";
import { describe, expect, test } from "vitest";

import { fakeClock, fakePhotoScaler, fakePhotoStore,fakeScheduler, fakeUuidSource, settled } from "../test/fakes";
import type { DeviceReadingSession, PendingWrite } from "./device-record";
import type { Answer, RecordedReadingSession, ScannedPages } from "./ports";
import { createScanning } from "./scanning";

const SESSION: DeviceReadingSession = {
  kind: "awaitingSummary",
  id: "session-1",
  bookId: "book-1",
  startedAt: "2026-03-14T16:00:00.000Z",
  stoppedAt: "2026-03-14T16:20:00.000Z",
  draft: "",
  scanned: false,
};
const PHOTO = new Blob(["page"], { type: "image/jpeg" });

function pages(...read: [number | undefined, number][]): Answer<ScannedPages> {
  return {
    kind: "confirmed",
    data: { pages: read.map(([number, words]) => (number === undefined ? { words } : { number, words })) },
  };
}

function counted(wordsRead: number, pagesRead: number): Answer<RecordedReadingSession> {
  return { kind: "confirmed", data: { state: "awaiting_summary", wordsRead, pagesRead } };
}

function made(answers: Answer<ScannedPages>[], unsent: PendingWrite[] = []) {
  const session = signal<DeviceReadingSession>(SESSION);
  const sender = signal<string | null>("account-1");
  const account = signal<string | null>("account-1");
  const pendingWrites = signal<readonly PendingWrite[]>(unsent);
  const sent: string[] = [];
  const takenAt: string[] = [];
  const clock = fakeClock();
  const signedOut: true[] = [];
  const removed: string[] = [];
  const removals: Answer<undefined>[] = [];
  const meanwhile: (() => void)[] = [];
  const counts: Answer<RecordedReadingSession>[] = [];
  const scheduler = fakeScheduler();
  const scanning = createScanning({
    scheduler,
    api: {
      getReadingSession: async () => Promise.resolve(counts.shift() ?? { kind: "unreachable" }),
      scanPages: async (_session, scanId, _photo, taken) => {
        sent.push(scanId);
        takenAt.push(taken);
        meanwhile.shift()?.();
        return Promise.resolve(answers.shift() ?? { kind: "unreachable" });
      },
      removeScan: async (_session, scanId) => {
        removed.push(scanId);
        return Promise.resolve(removals.shift() ?? { kind: "confirmed", data: undefined });
      },
    },
    photos: fakePhotoScaler(),
    store: fakePhotoStore(),
    session,
    pendingWrites,
    flush: async () => Promise.resolve(),
    newId: fakeUuidSource(),
    clock,
    account,
    sender,
    onNotSignedIn: () => signedOut.push(true),
  });
  return { scanning, session, sender, account, pendingWrites, sent, takenAt, clock, signedOut, meanwhile, removed, removals, counts, scheduler };
}

/** The identifier of the photo at the place in the list. */
function idOf(made: { readonly photos: { readonly value: readonly { readonly id: string }[] } }, place = 0): string {
  return made.photos.value[place]?.id ?? "";
}

describe("the photos that were taken", () => {
  test("SCAN-012 a photo tells its page numbers and words, and can be opened", async () => {
    const { scanning } = made([pages([12, 200], [13, 100]), pages([undefined, 5])]);
    scanning.add(PHOTO);
    scanning.add(PHOTO);
    expect(scanning.photos.value.map((photo) => photo.busy)).toEqual([true, true]);
    await settled();

    expect(scanning.photos.value.map(({ numbers, words, busy }) => [numbers, words, busy])).toEqual([
      ["12–13", "300", false],
      ["", "5", false],
    ]);
    expect(scanning.opened.value).toBeNull();
    scanning.open(idOf(scanning, 1));
    expect(scanning.opened.value).toMatchObject({ words: "5", image: PHOTO });
    scanning.close();
    expect(scanning.opened.value).toBeNull();
  });

  test("SCAN-010 a removed photo leaves the list and the words, and the core server is told", async () => {
    const { scanning, removed } = made([pages([12, 200]), pages([13, 100])]);
    scanning.add(PHOTO);
    scanning.add(PHOTO);
    await settled();
    const id = idOf(scanning);
    scanning.open(id);
    const changes = scanning.changes.value;

    scanning.remove(id);
    expect(scanning.opened.value).toBeNull();
    expect(scanning.words.value).toBe(100);
    await settled();

    expect(removed).toEqual([id]);
    expect(scanning.changes.value).toBeGreaterThan(changes);
  });

  test("SCAN-010 a photo that the core server refused is removed without telling it", async () => {
    const { scanning, removed } = made([{ kind: "rejected", code: "page_not_recognised" }]);
    scanning.add(PHOTO);
    await settled();

    scanning.remove(idOf(scanning));
    await settled();

    expect(scanning.photos.value).toEqual([]);
    expect(removed).toEqual([]);
  });

  test("SCAN-010 a photo that is removed while it is read is removed after its answer", async () => {
    const { scanning, removed, sent, meanwhile } = made([pages([12, 200])]);
    meanwhile.push(() => {
      scanning.remove(idOf(scanning));
      expect(removed).toEqual([]);
    });
    scanning.add(PHOTO);
    await settled();

    expect(removed).toEqual(sent);
    expect(scanning.photos.value).toEqual([]);
    expect(scanning.words.value).toBe(0);
  });

  test("SCAN-010 a removal that was not answered is sent again when the network returns", async () => {
    const { scanning, removed, removals } = made([pages([12, 200])]);
    removals.push({ kind: "unreachable" });
    scanning.add(PHOTO);
    await settled();
    scanning.remove(idOf(scanning));
    await settled();
    expect(scanning.photos.value).toEqual([]);

    scanning.wake();
    await settled();
    scanning.wake();
    await settled();

    expect(removed).toHaveLength(2);
  });

  test("DEVICE-004 a removal is sent only under the account that took the photo", async () => {
    const { scanning, sender, removed, removals } = made([pages([12, 200])]);
    removals.push({ kind: "unreachable" });
    scanning.add(PHOTO);
    await settled();
    scanning.remove(idOf(scanning));
    await settled();

    sender.value = "account-2";
    scanning.wake();
    await settled();

    expect(removed).toHaveLength(1);
  });
});

describe("the photos of the pages", () => {
  test("SCAN-008 each photo is sent and the words are counted", async () => {
    const { scanning } = made([pages([12, 200], [13, 100]), pages([13, 100], [undefined, 5])]);

    scanning.add(PHOTO);
    scanning.add(PHOTO);
    expect(scanning.photos.value.map((photo) => photo.message)).toEqual(["pageSending", "pageSending"]);
    await settled();

    // A numbered page that two photos show counts once.
    expect(scanning.words.value).toBe(305);
    expect(scanning.photos.value.map((photo) => photo.message)).toEqual(["pageRead", "pageRead"]);
    expect(scanning.sending.value).toBe(false);
  });

  test("SCAN-004 a photo that was not answered is sent again with its identifier", async () => {
    const { scanning, sent } = made([{ kind: "unreachable" }, pages([1, 3])]);

    scanning.add(PHOTO);
    await settled();
    const [failed] = scanning.photos.value;
    expect(failed).toMatchObject({ message: "pageNotSent", retry: true });
    scanning.retry(failed?.id ?? "");
    await settled();

    expect(sent).toEqual([failed?.id, failed?.id]);
    expect(scanning.words.value).toBe(3);
  });

  test("SCAN-009 a photo is sent with the moment at which it was taken, also when sent again", async () => {
    const { scanning, clock, takenAt } = made([{ kind: "unreachable" }, pages([1, 3]), pages([2, 3])]);
    const first = new Date(clock.now()).toISOString();

    scanning.add(PHOTO);
    await settled();
    clock.advance(5000);
    scanning.add(PHOTO);
    await settled();
    clock.advance(5000);
    scanning.retry(scanning.photos.value[0]?.id ?? "");
    await settled();

    const second = new Date(Date.parse(first) + 5000).toISOString();
    expect(takenAt).toEqual([first, second, first]);
  });

  test("a photo that shows no page is told and can only be removed", async () => {
    const { scanning } = made([{ kind: "rejected", code: "page_not_recognised" }]);

    scanning.add(PHOTO);
    await settled();
    const [failed] = scanning.photos.value;
    expect(failed).toMatchObject({ message: "rejectionPageNotRecognised", retry: false });
    scanning.remove(failed?.id ?? "");

    expect(scanning.photos.value).toEqual([]);
  });

  test("SCREEN-002 a photo waits for the stop of its reading session to reach the core server", async () => {
    const stop: PendingWrite = { kind: "stop", readingSessionId: "session-1", stoppedAt: "2026-03-14T16:20:00.000Z" };
    const { scanning, sent } = made([], [stop]);

    scanning.add(PHOTO);
    await settled();

    expect(sent).toEqual([]);
    expect(scanning.photos.value).toMatchObject([{ message: "pageNotSent", retry: true }]);
  });

  test("SCREEN-002 a photo that waited is sent once the writes of the device are answered", async () => {
    const stop: PendingWrite = { kind: "stop", readingSessionId: "session-1", stoppedAt: "2026-03-14T16:20:00.000Z" };
    const { scanning, pendingWrites } = made([pages([1, 3])], [stop]);
    scanning.add(PHOTO);
    await settled();

    pendingWrites.value = [];
    await settled();

    expect(scanning.words.value).toBe(3);
  });

  test("SCAN-004 a photo that was not sent is sent again when the network returns", async () => {
    const { scanning, sent } = made([{ kind: "unreachable" }, pages([1, 3])]);
    scanning.add(PHOTO);
    await settled();

    scanning.wake();
    await settled();

    expect(sent).toHaveLength(2);
    expect(scanning.words.value).toBe(3);
  });

  test("DEVICE-004 no photo is sent before the sign-in is confirmed", async () => {
    const { scanning, sender, sent } = made([pages([1, 3])]);
    sender.value = null;
    scanning.add(PHOTO);
    await settled();
    expect(sent).toEqual([]);

    sender.value = "account-1";
    await settled();

    expect(sent).toHaveLength(1);
  });

  test("SCAN-008 a photo that was not sent is sent although the next reading session has started", async () => {
    const { scanning, session, sent } = made([{ kind: "unreachable" }, pages([1, 3])]);
    scanning.add(PHOTO);
    await settled();

    session.value = { ...SESSION, id: "session-2" };
    scanning.wake();
    await settled();

    expect(sent).toHaveLength(2);
    expect(sent[1]).toBe(sent[0]);
    // The photo belongs to the session before, so this one lists none.
    expect(scanning.photos.value).toEqual([]);
  });

  test("DEVICE-004 a photo is sent only under the sign-in of the account that took it", async () => {
    const { scanning, sender, account, sent } = made([{ kind: "unreachable" }, pages([1, 3])]);
    scanning.add(PHOTO);
    await settled();

    account.value = "account-2";
    sender.value = "account-2";
    scanning.wake();
    await settled();
    expect(sent).toHaveLength(1);

    account.value = "account-1";
    sender.value = "account-1";
    scanning.wake();
    await settled();
    expect(sent).toHaveLength(2);
  });

  test("DEVICE-004 a late answer of an ended sign-in signs nobody out", async () => {
    const { scanning, sender, signedOut, meanwhile } = made([{ kind: "notSignedIn" }]);
    meanwhile.push(() => {
      sender.value = "account-2";
    });

    scanning.add(PHOTO);
    await settled();

    expect(signedOut).toEqual([]);
  });

  test("an answer that the sign-in ended is told", async () => {
    const { scanning, signedOut } = made([{ kind: "notSignedIn" }]);

    scanning.add(PHOTO);
    await settled();

    expect(signedOut).toEqual([true]);
  });

  test("SCAN-017 the words and pages are those that the core server counts", async () => {
    const { scanning, counts } = made([pages([12, 200]), pages([13, 100])]);
    counts.push(counted(250, 2), counted(260, 2));

    scanning.add(PHOTO);
    await settled();
    expect([scanning.words.value, scanning.pages.value]).toEqual([250, 2]);

    scanning.add(PHOTO);
    await settled();
    expect([scanning.words.value, scanning.pages.value]).toEqual([260, 2]);
  });

  test("SCAN-017 the device counts itself while the core server does not answer", async () => {
    const { scanning, counts, scheduler } = made([pages([12, 200])]);

    scanning.add(PHOTO);
    await settled();
    expect([scanning.words.value, scanning.pages.value]).toEqual([200, 1]);

    counts.push(counted(150, 1));
    scheduler.runNext();
    await settled();
    expect([scanning.words.value, scanning.pages.value]).toEqual([150, 1]);
  });

  test("SCAN-017 a removed photo leaves the count before the core server answers", async () => {
    const { scanning, counts, removals } = made([pages([12, 200]), pages([13, 100])]);
    counts.push(counted(300, 2), counted(300, 2));
    scanning.add(PHOTO);
    scanning.add(PHOTO);
    await settled();
    removals.push({ kind: "unreachable" });

    scanning.remove(idOf({ photos: scanning.photos }));
    await settled();
    expect([scanning.words.value, scanning.pages.value]).toEqual([100, 1]);

    counts.push(counted(90, 1));
    scanning.wake();
    await settled();
    expect([scanning.words.value, scanning.pages.value]).toEqual([90, 1]);
  });

  test("the photos of another reading session are not shown", async () => {
    const { scanning, session } = made([pages([1, 3])]);
    scanning.add(PHOTO);
    await settled();

    session.value = { ...SESSION, id: "session-2" };

    expect(scanning.photos.value).toEqual([]);
    expect(scanning.words.value).toBe(0);
  });
});
