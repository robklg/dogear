import { signal } from "@preact/signals";
import { describe, expect, test } from "vitest";

import { bookworm, device, fox } from "../test/app";
import { fakeClock, fakePhotoScaler, fakePhotoStore,fakeScheduler, fakeUuidSource, settled, type FakeCoreServer } from "../test/fakes";
import { refused, useLeftHalf, withPhoto } from "../test/scanning";
import type { DeviceReadingSession, Step } from "./device-record";
import type { Answer, CodeOf,PhotoScaler, RecordedReadingSession, RejectionCode, ScannedPages } from "./ports";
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

type ScanAnswer = Answer<ScannedPages, CodeOf<"scanPages">>;

function pages(...read: [number | undefined, number][]): ScanAnswer {
  return {
    kind: "confirmed",
    data: { pages: read.map(([number, words]) => (number === undefined ? { words } : { number, words })) },
  };
}

function counted(wordsRead: number, pagesRead: number): Answer<RecordedReadingSession> {
  return { kind: "confirmed", data: { state: "awaiting_summary", wordsRead, pagesRead } };
}

function made(
  answers: ScanAnswer[],
  unstoppedAtFirst: string[] = [],
  isHeld = true,
  photos: PhotoScaler = fakePhotoScaler(),
) {
  const session = signal<DeviceReadingSession>(SESSION);
  const sender = signal<string | null>("account-1");
  const account = signal<string | null>("account-1");
  const unstopped = signal<ReadonlySet<string>>(new Set(unstoppedAtFirst));
  const sentAgain: Step[] = [];
  const flush: { run: () => Promise<void> } = { run: async () => Promise.resolve() };
  const sent: string[] = [];
  const takenAt: string[] = [];
  const clock = fakeClock();
  const signedOut: true[] = [];
  const removed: string[] = [];
  const removals: Answer<undefined, CodeOf<"removeScan">>[] = [];
  const meanwhile: (() => void)[] = [];
  const counts: Answer<RecordedReadingSession>[] = [];
  const scheduler = fakeScheduler();
  const store = fakePhotoStore();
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
    photos,
    store,
    session,
    aside: signal(new Set<string>()),
    unstopped,
    flush: async () => flush.run(),
    // As the logic does: the reading session is without a stop until it is sent.
    sendAgain: (id, from) => {
      sentAgain.push(from);
      if (isHeld) {
        unstopped.value = new Set([id]);
      }
      return isHeld;
    },
    newId: fakeUuidSource(),
    clock,
    account,
    sender,
    onNotSignedIn: () => signedOut.push(true),
  });
  return { scanning, session, sender, account, unstopped, sentAgain, flush, store, sent, takenAt, clock, signedOut, meanwhile, removed, removals, counts, scheduler };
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

  test.each([
    ["the left page", pages([undefined, 107], [125, 170]), "124–125"],
    ["the right page", pages([126, 201], [undefined, 128]), "126–127"],
    ["both pages", pages([undefined, 107], [undefined, 170]), ""],
    ["the page before page 1", pages([undefined, 40], [1, 170]), "1"],
  ])("SCAN-012 a photo tells the number that %s does not print, by the page beside it", async (_name, answer, numbers) => {
    const { scanning } = made([answer]);
    scanning.add(PHOTO);
    await settled();

    expect(scanning.photos.value[0]?.numbers).toBe(numbers);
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

  test("DEVICE-005 a removal answered 'not signed in' after a new sign-in is sent again", async () => {
    const { scanning, sender, removed, removals, scheduler } = made([pages([12, 200])]);
    scanning.add(PHOTO);
    await settled();
    removals.push({ kind: "notSignedIn" });
    scanning.remove(idOf(scanning));
    sender.value = null;
    sender.value = "account-1";
    await settled();
    while (removed.length < 2 && scheduler.delays().length > 0) {
      scheduler.runNext();
      await settled();
    }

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
    const { scanning, sent } = made([], ["session-1"]);

    scanning.add(PHOTO);
    await settled();

    expect(sent).toEqual([]);
    expect(scanning.photos.value).toMatchObject([{ message: "pageNotSent", retry: true }]);
  });

  test("SCREEN-002 a photo that waited is sent once the stop of its reading session is confirmed", async () => {
    const { scanning, unstopped } = made([pages([1, 3])], ["session-1"]);
    scanning.add(PHOTO);
    await settled();

    unstopped.value = new Set();
    await settled();

    expect(scanning.words.value).toBe(3);
  });

  test("DEVICE-009 a photo is sent while another reading session waits for its stop", async () => {
    const { scanning, sent } = made([pages([1, 3])], ["session-0"]);

    scanning.add(PHOTO);
    await settled();

    expect(sent).toHaveLength(1);
  });

  test("DEVICE-009 a photo leaves with the stop of its reading session, while other writes get no answer", async () => {
    const { scanning, unstopped, flush } = made([pages([1, 3])], ["session-1"]);
    flush.run = async () => new Promise(() => undefined);
    scanning.add(PHOTO);
    await settled();

    unstopped.value = new Set();
    await settled();

    expect(scanning.words.value).toBe(3);
  });

  test("DEVICE-008 a photo without an answer is sent again after a growing pause, until it is read", async () => {
    const { scanning, sent, scheduler, counts } = made([{ kind: "unreachable" }, { kind: "failed" }, pages([1, 3])]);
    counts.push(counted(3, 1));

    scanning.add(PHOTO);
    await settled();
    expect(scheduler.delays()).toEqual([1_000]);
    scheduler.runNext();
    await settled();
    expect(scheduler.delays()).toEqual([2_000]);
    scheduler.runNext();
    await settled();

    expect(new Set(sent).size).toBe(1);
    expect(sent).toHaveLength(3);
    expect(scheduler.delays()).toEqual([]);
  });

  test("DEVICE-008 a photo that is removed or refused for good is sent no more", async () => {
    const { scanning, scheduler } = made([{ kind: "unreachable" }, { kind: "rejected", code: "page_not_recognised" }]);
    scanning.add(PHOTO);
    await settled();
    scheduler.runNext();
    await settled();

    expect(scheduler.delays()).toEqual([]);
  });

  test.each([
    ["reading_session_unknown", "start"],
    ["reading_session_not_stopped", "stop"],
  ] as const)("DEVICE-006 a photo refused as %s waits until its reading session is sent again", async (code, from) => {
    const { scanning, sent, sentAgain, unstopped } = made([{ kind: "rejected", code }, pages([1, 3])]);
    scanning.add(PHOTO);
    await settled();
    expect(sentAgain).toEqual([from]);
    expect(scanning.photos.value).toMatchObject([{ message: "pageNotSent", retry: true }]);

    unstopped.value = new Set();
    await settled();

    expect(sent).toHaveLength(2);
    expect(scanning.words.value).toBe(3);
  });

  test("DEVICE-006 a photo of a reading session that nobody holds is refused", async () => {
    const { scanning, scheduler } = made([{ kind: "rejected", code: "reading_session_unknown" }], [], false);

    scanning.add(PHOTO);
    await settled();

    expect(scanning.photos.value).toMatchObject([{ retry: false, failed: true }]);
    expect(scheduler.delays()).toEqual([]);
  });

  test("DEVICE-007 the photos of a discarded reading session are gone, also after a late answer", async () => {
    const { scanning, meanwhile, store } = made([{ kind: "unreachable" }]);
    meanwhile.push(() => {
      scanning.discard("session-1");
    });

    scanning.add(PHOTO);
    await settled();

    expect(scanning.photos.value).toEqual([]);
    expect(scanning.waitingSessions.value).toEqual(new Set());
    expect(store.records.size).toBe(0);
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

/** A scaler that scales each photo only when the test lets it. */
function heldScaler() {
  const inner = fakePhotoScaler();
  const started: Blob[] = [];
  const waiting: (() => void)[] = [];
  const scaler: PhotoScaler = {
    scale: async (image) => {
      started.push(image);
      await new Promise<void>((resolve) => {
        waiting.push(resolve);
      });
      return inner.scale(image);
    },
  };
  return {
    scaler,
    started,
    next: async () => {
      waiting.shift()?.();
      await settled();
    },
  };
}

function chosen(...names: string[]): readonly Blob[] {
  return names.map((name) => new Blob([name], { type: name === "broken" ? "text/plain" : "image/jpeg" }));
}

describe("several photos at once", () => {
  test.each([
    ["the clock stands still", 0],
    ["the clock went back", -60_000],
  ])("SCAN-042 they are sent with rising moments in their order when %s", async (_when, shift) => {
    const { scanning, takenAt, sent, clock } = made([pages([12, 1])]);
    await settled();
    scanning.add(PHOTO);
    await settled();
    clock.advance(shift);

    chosen("one", "two").forEach(scanning.add);
    await settled();

    const moments = takenAt.map((moment) => Date.parse(moment));
    expect(moments).toEqual([...moments].sort((one, other) => one - other));
    expect(new Set(moments).size).toBe(3);
    expect(sent).toEqual(scanning.photos.value.map((photo) => photo.id));
  });

  test("SCAN-042 they are scaled one at a time, and each is stored and sent before the answer of the one before", async () => {
    const held = heldScaler();
    // The first photo never gets its answer.
    const silent = new Promise<never>(() => undefined) as unknown as ScanAnswer;
    const { scanning, store, sent } = made([silent], [], true, held.scaler);
    await settled();
    chosen("one", "two").forEach(scanning.add);
    await settled();
    expect(held.started).toHaveLength(1);
    expect(scanning.photos.value.map((photo) => photo.image)).toEqual([null, null]);
    expect(store.records.size).toBe(0);

    await held.next();

    expect(held.started).toHaveLength(2);
    expect(store.records.size).toBe(1);
    expect(sent).toHaveLength(1);
    expect(scanning.photos.value.map((photo) => photo.image === null)).toEqual([false, true]);

    await held.next();
    expect(store.records.size).toBe(2);
  });

  test("SCAN-042 one that cannot be read has no picture and holds up no other", async () => {
    const { scanning, sent } = made([pages([12, 1])]);
    await settled();

    chosen("broken", "good").forEach(scanning.add);
    await settled();

    expect(scanning.photos.value.map(({ message, image }) => [message, image === null])).toEqual([
      ["rejectionPagePhotoMalformed", true],
      ["pageRead", false],
    ]);
    expect(sent).toHaveLength(1);
  });

  test("SCAN-042 one that is removed while it waits is not scaled", async () => {
    const held = heldScaler();
    const { scanning } = made([], [], true, held.scaler);
    await settled();
    chosen("one", "two", "three").forEach(scanning.add);
    await settled();

    scanning.remove(idOf(scanning, 1));
    await held.next();
    await held.next();

    expect(held.started).toHaveLength(2);
    expect(scanning.photos.value).toHaveLength(2);
  });
});

// The refusals after which the core server may hold the photo.
const HELD = ["page_not_recognised", "scans_too_many", "page_reading_unavailable"] as const;

function rejected(code: CodeOf<"scanPages">): ScanAnswer {
  return { kind: "rejected", code };
}

describe("a refused photo is removed everywhere", () => {
  test.each(HELD)("DEVICE-027 a photo refused with %s and removed is removed on the core server", async (code) => {
    const { scanning, removed, sent, store } = made([rejected(code)]);
    scanning.add(PHOTO);
    await settled();

    scanning.remove(idOf(scanning));
    await settled();

    expect(scanning.photos.value).toEqual([]);
    expect(removed).toEqual(sent);
    expect(store.records.size).toBe(0);
  });

  test.each(HELD)("DEVICE-027 a photo removed while it is read and refused with %s is removed after it", async (code) => {
    const { scanning, removed, sent, meanwhile, store } = made([rejected(code)]);
    meanwhile.push(() => {
      scanning.remove(idOf(scanning));
      expect(removed).toEqual([]);
    });

    scanning.add(PHOTO);
    await settled();

    expect(removed).toEqual(sent);
    expect(scanning.photos.value).toEqual([]);
    expect(store.records.size).toBe(0);
  });

  test("DEVICE-027 a photo refused as malformed and removed is forgotten without a request", async () => {
    const { scanning, removed, store } = made([rejected("page_photo_malformed")]);
    scanning.add(PHOTO);
    await settled();

    scanning.remove(idOf(scanning));
    await settled();

    expect(removed).toEqual([]);
    expect(store.records.size).toBe(0);
  });

  test("DEVICE-027 a photo removed while it is read and refused as malformed leaves no removal", async () => {
    const { scanning, removed, meanwhile, store } = made([rejected("page_photo_malformed")]);
    meanwhile.push(() => {
      scanning.remove(idOf(scanning));
    });

    scanning.add(PHOTO);
    await settled();

    expect(removed).toEqual([]);
    expect(store.records.size).toBe(0);
  });

  test("DEVICE-027 a region of a photo without a page has that photo removed on the core server", async () => {
    const page = await withPhoto(refused("page_not_recognised"));

    await useLeftHalf(page);

    expect(page.removed).toEqual([page.sent[0]?.id]);
  });

  test.each(["page_not_recognised", "scans_too_many", "page_photo_malformed", "page_photo_too_large"] as const)(
    "DEVICE-027 the retake of a photo refused with %s forgets it without a removal",
    async (code) => {
      const { scanning, removed, store } = made([rejected(code), pages([12, 200])]);
      scanning.add(PHOTO);
      await settled();
      const first = idOf(scanning);

      scanning.retake(first);
      scanning.add(PHOTO);
      await settled();

      expect(removed).toEqual([]);
      expect(scanning.photos.value.map(({ id }) => id)).not.toContain(first);
      expect(scanning.photos.value).toHaveLength(1);
      expect([...store.records.keys()]).not.toContain(first);
    },
  );

  test("DEVICE-027 the retake of a photo that waits for the page reader sends no removal", async () => {
    const { scanning, removed } = made([rejected("page_reading_unavailable"), pages([12, 200])]);
    scanning.add(PHOTO);
    await settled();

    scanning.retake(idOf(scanning));
    scanning.add(PHOTO);
    await settled();

    expect(removed).toEqual([]);
  });

  /**
   * A device on which bookworm has stopped reading, so the screen of the pages is next. The app takes the functions of
   * the core server when it opens, so what a test replaces goes in before that.
   */
  async function stopped(replace: (server: FakeCoreServer) => void) {
    const reader = device();
    reader.server.holdSignIn(bookworm);
    replace(reader.server);
    const app = await reader.open();
    await settled();
    app.logic.reading.start(fox.id);
    await settled();
    reader.clock.advance(20 * 60_000);
    app.logic.reading.stop();
    await settled();
    return { ...reader, ...app };
  }

  /** The reader takes a photo of the pages that the core server refuses with this code. */
  async function takeRefused(reader: Awaited<ReturnType<typeof stopped>>, code: RejectionCode): Promise<string> {
    reader.server.rejectNextScan(code);
    reader.logic.scanning.add(PHOTO);
    await settled();
    return idOf(reader.logic.scanning);
  }

  test("DEVICE-027 ASM-013 the pages are told to be complete only after the removal is answered", async () => {
    const log: string[] = [];
    let answer = (): void => undefined;
    const held = new Promise<void>((resolve) => {
      answer = resolve;
    });
    const reader = await stopped((server) => {
      const remove = server.removeScan;
      server.removeScan = async (...args) => {
        await held;
        log.push("removed");
        return remove(...args);
      };
      const complete = server.requestAssessment;
      server.requestAssessment = async (...args) => {
        log.push("complete");
        return complete(...args);
      };
    });
    const id = await takeRefused(reader, "page_not_recognised");

    reader.logic.scanning.remove(id);
    reader.logic.reading.markScanned(true);
    reader.logic.reading.markWordsDone(true);
    reader.logic.reading.changeDraft("A fox outwits a crow.");
    reader.logic.reading.submit();
    await settled();
    expect(log).toEqual([]);

    answer();
    await settled();

    expect(log).toEqual(["removed", "complete"]);
  });

  test("DEVICE-027 the retake in the camera of a photo without a page sends no removal", async () => {
    const reader = device();
    reader.server.holdSignIn(bookworm);
    let removals = 0;
    const remove = reader.server.removeScan;
    reader.server.removeScan = async (...args) => {
      removals += 1;
      return remove(...args);
    };
    let app = await reader.open();
    await settled();
    app.logic.reading.start(fox.id);
    await settled();
    reader.clock.advance(10 * 60_000);
    app.logic.reading.tick();
    const camera = () => app.logic.readingCamera;
    camera().open();
    await settled();
    reader.server.rejectNextScan("page_not_recognised");
    camera().shutter()(PHOTO);
    await settled();
    camera().close();
    await settled();
    camera().open();
    await settled();
    const first = camera().taken.value[0]?.id;

    camera().takeAgain();
    camera().shutter()(PHOTO);
    await settled();
    app.close();
    app = await reader.open();
    await settled();

    expect(removals).toBe(0);
    expect(app.logic.scanning.photos.value.map(({ id }) => id)).not.toContain(first);
    expect(app.logic.scanning.photos.value).toHaveLength(1);
  });
});
