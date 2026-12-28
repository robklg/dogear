// The photos across a reload: a second `made` on the same store is the page
// that the browser loads after it.
import { signal } from "@preact/signals";
import { describe, expect, test } from "vitest";

import { fakeClock, fakePhotoScaler, fakePhotoStore, fakeScheduler, fakeUuidSource, settled } from "../test/fakes";
import type { DeviceReadingSession } from "./device-record";
import type { Answer, CodeOf,RecordedReadingSession, ScannedPages, UuidSource } from "./ports";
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
const NONE: DeviceReadingSession = { kind: "none" };
const PHOTO = new Blob(["page"], { type: "image/jpeg" });
type ScanAnswer = Answer<ScannedPages, CodeOf<"scanPages">>;
const PAGE: ScanAnswer = { kind: "confirmed", data: { pages: [{ number: 12, words: 200 }] } };
const UNREACHABLE: ScanAnswer = { kind: "unreachable" };

interface Kept {
  readonly store: ReturnType<typeof fakePhotoStore>;
  readonly newId: UuidSource;
}

function kept(): Kept {
  return { store: fakePhotoStore(), newId: fakeUuidSource() };
}

function made(
  { store, newId }: Kept,
  answers: (ScanAnswer | Promise<ScanAnswer>)[] = [],
  unstoppedAtFirst: string[] = [],
) {
  const session = signal<DeviceReadingSession>(SESSION);
  const sender = signal<string | null>("account-1");
  const account = signal<string | null>("account-1");
  const unstopped = signal<ReadonlySet<string>>(new Set(unstoppedAtFirst));
  const sent: { readonly id: string; readonly takenAt: string }[] = [];
  const removed: string[] = [];
  const removals: Answer<undefined, CodeOf<"removeScan">>[] = [];
  const counts: Answer<RecordedReadingSession>[] = [];
  const scaler = fakePhotoScaler();
  const scanning = createScanning({
    scheduler: fakeScheduler(),
    api: {
      getReadingSession: async () => Promise.resolve(counts.shift() ?? { kind: "unreachable" }),
      scanPages: async (_session, id, _photo, takenAt) => {
        sent.push({ id, takenAt });
        return Promise.resolve(answers.shift() ?? UNREACHABLE);
      },
      removeScan: async (_session, id) => {
        removed.push(id);
        return Promise.resolve(removals.shift() ?? { kind: "confirmed", data: undefined });
      },
    },
    photos: scaler,
    store,
    session,
    aside: signal(new Set<string>()),
    unstopped,
    flush: async () => Promise.resolve(),
    sendAgain: () => false,
    newId,
    clock: fakeClock(),
    account,
    sender,
    onNotSignedIn: () => undefined,
  });
  return { scanning, session, sender, account, sent, removed, removals, counts, scaler };
}

function messagesOf(made: { readonly scanning: ReturnType<typeof createScanning> }): string[] {
  return made.scanning.photos.value.map((photo) => photo.message);
}

async function takenAndAnswered(device: Kept, answer: ScanAnswer) {
  const before = made(device, [answer]);
  await settled();
  before.scanning.add(PHOTO);
  await settled();
  return before;
}

describe("photos after a reload", () => {
  test("DEVICE-005 a read photo shows with its picture, numbers and words", async () => {
    const device = kept();
    await takenAndAnswered(device, PAGE);

    const after = made(device);
    await settled();

    expect(after.scanning.photos.value).toMatchObject([{ message: "pageRead", numbers: "12", words: "200" }]);
    expect(after.scanning.photos.value[0]?.image?.type).toBe("image/jpeg");
    expect(after.scanning.photos.value[0]?.image?.size).toBeGreaterThan(0);
    expect(after.scanning.words.value).toBe(200);
    expect(after.sent).toEqual([]);
  });

  test("DEVICE-005 a refused photo shows why", async () => {
    const device = kept();
    await takenAndAnswered(device, { kind: "rejected", code: "page_not_recognised" });

    const after = made(device);
    await settled();

    expect(messagesOf(after)).toEqual(["rejectionPageNotRecognised"]);
  });

  test("DEVICE-005 a photo taken while the stored ones load is kept, after them", async () => {
    const device = kept();
    await takenAndAnswered(device, PAGE);

    const after = made(device, [{ kind: "rejected", code: "page_not_recognised" }]);
    after.scanning.add(PHOTO);
    await settled();

    expect(messagesOf(after)).toEqual(["pageRead", "rejectionPageNotRecognised"]);
  });

  test("DEVICE-005 answered photos are deleted once the reader has left the reading session", async () => {
    const device = kept();
    const before = made(device, [PAGE, UNREACHABLE]);
    await settled();
    before.scanning.add(PHOTO);
    before.scanning.add(PHOTO);
    await settled();

    before.session.value = NONE;
    await settled();

    expect([...device.store.records.values()]).toMatchObject([{ kind: "photo", outcome: { kind: "notSent" } }]);
  });

  test("DEVICE-005 Done deletes the answered photos", async () => {
    const device = kept();
    const before = await takenAndAnswered(device, PAGE);
    const submitted = {
      kind: "submitted",
      id: "session-1",
      bookId: "book-1",
      startedAt: SESSION.startedAt,
      stoppedAt: SESSION.stoppedAt,
      summary: "A hare naps.",
    } as const;

    before.session.value = { ...submitted, left: false };
    await settled();
    expect(device.store.records.size).toBe(1);

    before.session.value = { ...submitted, left: true };
    await settled();
    expect(device.store.records.size).toBe(0);
  });

  test("DEVICE-005 a photo that another tab removed does not come back", async () => {
    const device = kept();
    // The core server answers a repeated photo that was removed with no page.
    const before = await takenAndAnswered(device, { kind: "confirmed", data: { pages: [] } });

    expect(before.scanning.photos.value).toEqual([]);
    expect(device.store.records.size).toBe(0);
  });

  test("DEVICE-005 a photo that is answered after the reader has left is deleted", async () => {
    const device = kept();
    const before = await takenAndAnswered(device, UNREACHABLE);
    before.session.value = NONE;

    const after = made(device, [PAGE]);
    after.session.value = NONE;
    await settled();

    expect(after.sent).toHaveLength(1);
    expect(device.store.records.size).toBe(0);
  });

  test("DEVICE-005 a photo of a reading session that the device no longer shows is deleted at the start", async () => {
    const device = kept();
    await takenAndAnswered(device, PAGE);

    const after = made(device);
    after.session.value = NONE;
    await settled();

    expect(device.store.records.size).toBe(0);
  });

  test("DEVICE-004 another account sees no photo, sends none and deletes none", async () => {
    const device = kept();
    await takenAndAnswered(device, UNREACHABLE);

    const after = made(device, [PAGE]);
    after.account.value = "account-2";
    after.sender.value = "account-2";
    after.session.value = NONE;
    await settled();
    after.scanning.wake();
    await settled();

    expect(after.scanning.photos.value).toEqual([]);
    expect(after.sent).toEqual([]);
    expect(device.store.records.size).toBe(1);
  });

  test("DEVICE-008 a photo without an answer is sent again with its identifier and moment", async () => {
    const device = kept();
    const before = await takenAndAnswered(device, UNREACHABLE);

    const after = made(device, [PAGE]);
    await settled();

    expect(after.sent).toEqual(before.sent);
    expect(messagesOf(after)).toEqual(["pageRead"]);
    expect(after.scanning.words.value).toBe(200);
  });

  test("DEVICE-005 a removed photo stays removed", async () => {
    const device = kept();
    const before = await takenAndAnswered(device, PAGE);
    before.scanning.remove(before.scanning.photos.value[0]?.id ?? "");
    await settled();

    const after = made(device);
    await settled();

    expect(after.scanning.photos.value).toEqual([]);
    expect(after.removed).toEqual([]);
    expect(device.store.records.size).toBe(0);
  });

  test("DEVICE-005 a removal without an answer is sent after the reload", async () => {
    const device = kept();
    const before = await takenAndAnswered(device, PAGE);
    before.removals.push({ kind: "unreachable" });
    const id = before.scanning.photos.value[0]?.id ?? "";
    before.scanning.remove(id);
    await settled();

    const after = made(device);
    await settled();

    expect(after.scanning.photos.value).toEqual([]);
    expect(after.removed).toEqual([id]);
    expect(device.store.records.size).toBe(0);
  });

  test("DEVICE-005 a photo that is removed while it is sent stays removed", async () => {
    const device = kept();
    // The reload comes before the answer.
    const unanswered = new Promise<ScanAnswer>(() => undefined);
    const before = made(device, [unanswered]);
    await settled();
    before.scanning.add(PHOTO);
    await settled();
    expect(before.sent).toHaveLength(1);
    const id = before.scanning.photos.value[0]?.id ?? "";
    before.scanning.remove(id);

    expect([...device.store.records.values()]).toMatchObject([{ kind: "removal", id }]);

    const after = made(device);
    await settled();

    expect(after.scanning.photos.value).toEqual([]);
    expect(after.removed).toEqual([id]);
  });

  test("DEVICE-005 a photo taken without a connection is stored scaled", async () => {
    const device = kept();
    const before = made(device, [], ["session-1"]);
    await settled();

    before.scanning.add(PHOTO);
    await settled();

    expect(before.scaler.scaled).toHaveLength(1);
    expect([...device.store.records.values()]).toMatchObject([
      { kind: "photo", photo: { mediaType: "image/jpeg" }, outcome: { kind: "notSent" } },
    ]);
  });

  test("DEVICE-005 a photo that cannot be scaled is told and not sent", async () => {
    const device = kept();
    const before = made(device);
    await settled();

    before.scanning.add(new Blob(["no image"], { type: "text/plain" }));
    await settled();

    expect(messagesOf(before)).toEqual(["rejectionPagePhotoMalformed"]);
    expect(before.sent).toEqual([]);
    expect(device.store.records.size).toBe(0);
  });
});

describe("sending what waits", () => {
  test("SCREEN-025 a photo without an answer waits, a read one does not", async () => {
    const before = made(kept(), [UNREACHABLE, PAGE]);
    await settled();
    expect(before.scanning.waiting.value).toBe(false);

    before.scanning.add(PHOTO);
    await settled();
    expect(before.scanning.waiting.value).toBe(true);

    before.scanning.wake();
    await settled();
    expect(before.scanning.waiting.value).toBe(false);
  });

  test("SCREEN-025 a photo that the page reader could not read now is sent again", async () => {
    const before = made(kept(), [{ kind: "rejected", code: "page_reading_unavailable" }, PAGE]);
    await settled();
    before.scanning.add(PHOTO);
    await settled();
    expect(before.scanning.waiting.value).toBe(true);

    before.scanning.wake();
    await settled();

    expect(messagesOf(before)).toEqual(["pageRead"]);
  });

  test("SCREEN-025 a removal without an answer waits", async () => {
    const before = made(kept(), [PAGE]);
    before.removals.push({ kind: "unreachable" });
    await settled();
    before.scanning.add(PHOTO);
    await settled();
    before.scanning.remove(before.scanning.photos.value[0]?.id ?? "");
    await settled();

    expect(before.scanning.waiting.value).toBe(true);
  });

  test("SCREEN-025 a photo that shows no page does not wait", async () => {
    const before = made(kept(), [{ kind: "rejected", code: "page_not_recognised" }]);
    await settled();

    before.scanning.add(PHOTO);
    await settled();

    expect(before.scanning.waiting.value).toBe(false);
  });
});

describe("a refused photo after a reload", () => {
  const HELD = ["page_not_recognised", "scans_too_many", "page_reading_unavailable"] as const;

  test.each(HELD)(
    "DEVICE-027 a photo refused with %s is removed on the core server, also after an outage and a reload",
    async (code) => {
      const device = kept();
      const refusal: ScanAnswer = { kind: "rejected", code };
      await takenAndAnswered(device, refusal);

      // The page reader may still be down: the photo is sent again and refused again.
      const before = made(device, [refusal]);
      await settled();
      before.removals.push({ kind: "unreachable" });
      const id = before.scanning.photos.value[0]?.id ?? "";
      before.scanning.remove(id);
      await settled();

      const after = made(device);
      await settled();

      expect(after.scanning.photos.value).toEqual([]);
      expect(after.removed).toEqual([id]);
      expect(device.store.records.size).toBe(0);
    },
  );

  // The page after the reload never sees the answer, so its code plays no part.
  test("DEVICE-027 a photo removed while it is read is removed by the page after a reload", async () => {
    const device = kept();
    const before = made(device, [new Promise<ScanAnswer>(() => undefined)]);
    await settled();
    before.scanning.add(PHOTO);
    await settled();
    const id = before.scanning.photos.value[0]?.id ?? "";
    before.scanning.remove(id);
    expect(before.removed).toEqual([]);

    const after = made(device);
    await settled();

    expect(after.scanning.photos.value).toEqual([]);
    expect(after.removed).toEqual([id]);
    expect(device.store.records.size).toBe(0);
  });

  test("DEVICE-027 a photo refused as malformed is forgotten without a request after a reload", async () => {
    const device = kept();
    await takenAndAnswered(device, { kind: "rejected", code: "page_photo_malformed" });

    const after = made(device);
    await settled();
    after.scanning.remove(after.scanning.photos.value[0]?.id ?? "");
    await settled();

    expect(after.removed).toEqual([]);
    expect(device.store.records.size).toBe(0);
  });
});

describe("the count of the core server", () => {
  test("SCAN-017 it is asked for and told although the device holds no photo", async () => {
    const before = made(kept());
    before.counts.push({ kind: "confirmed", data: { state: "awaiting_summary", wordsRead: 250, pagesRead: 2 } });
    await settled();
    expect(before.scanning.counted.value).toBe(false);

    before.scanning.recount();
    await settled();

    expect([before.scanning.words.value, before.scanning.pages.value]).toEqual([250, 2]);
    expect(before.scanning.counted.value).toBe(true);
    expect(before.scanning.leaveLabel.value).toBe("scanDoneAction");
  });
});
