// The photos that the core server names to take again. A second `made` on the
// same device is the page that the browser loads after a reload.
import { signal } from "@preact/signals";
import { describe, expect, test } from "vitest";

import { fakeClock, fakePhotoScaler, fakePhotoStore, fakeScheduler, fakeUuidSource, settled } from "../test/fakes";
import type { DeviceReadingSession } from "./device-record";
import type { Answer, CodeOf, PhotoToRetake, RecordedReadingSession, ScannedPages, UuidSource } from "./ports";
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
const PAGE: ScanAnswer = { kind: "confirmed", data: { pages: [{ number: 12, words: 200 }] } };
const NO_PAGE: ScanAnswer = { kind: "rejected", code: "page_not_recognised" };
const UNREACHABLE = { kind: "unreachable" } as const;

interface Device {
  readonly store: ReturnType<typeof fakePhotoStore>;
  readonly newId: UuidSource;
}

function made({ store, newId }: Device = { store: fakePhotoStore(), newId: fakeUuidSource() }) {
  const session = signal<DeviceReadingSession>(SESSION);
  const clock = fakeClock();
  const scheduler = fakeScheduler();
  const sent: { readonly id: string; readonly takenAt: string; readonly retakeOf: string | undefined }[] = [];
  const answers: (ScanAnswer | Promise<ScanAnswer>)[] = [];
  // What the core server names from now on, or null while it cannot be reached.
  const named: { photos: readonly PhotoToRetake[] | null; notUsed: readonly string[] } = { photos: [], notUsed: [] };
  const scanning = createScanning({
    scheduler,
    api: {
      getReadingSession: async (): Promise<Answer<RecordedReadingSession>> =>
        Promise.resolve(
          named.photos === null
            ? UNREACHABLE
            : {
                kind: "confirmed",
                data: {
                  state: "awaiting_summary",
                  wordsRead: 200,
                  pagesRead: 1,
                  photosToRetake: named.photos,
                  photosNotUsed: named.notUsed,
                },
              },
        ),
      scanPages: async (_session, id, _photo, takenAt, retakeOf) => {
        sent.push({ id, takenAt, retakeOf });
        return Promise.resolve(answers.shift() ?? PAGE);
      },
      removeScan: async () => Promise.resolve({ kind: "confirmed", data: undefined }),
    },
    photos: fakePhotoScaler(),
    store,
    session,
    aside: signal(new Set<string>()),
    unstopped: signal<ReadonlySet<string>>(new Set()),
    flush: async () => Promise.resolve(),
    sendAgain: () => false,
    newId,
    clock,
    account: signal<string | null>("account-1"),
    sender: signal<string | null>("account-1"),
    onNotSignedIn: () => undefined,
  });
  return { device: { store, newId }, scanning, session, clock, scheduler, sent, answers, named };
}

type Made = ReturnType<typeof made>;

function idOf({ scanning }: Made, place = 0): string {
  return scanning.photos.value[place]?.id ?? "";
}

function marks({ scanning }: Made): (string | null)[] {
  return scanning.photos.value.map((photo) => photo.mark);
}

/** A page with one photo that the core server names. */
async function marked(reason: PhotoToRetake["reason"] = "cut_off"): Promise<Made> {
  const page = made();
  await settled();
  page.answers.push(
    // Named before the answer, because the count is asked for right after it.
    Promise.resolve(PAGE).then((answer) => {
      page.named.photos = [{ scanId: idOf(page), reason }];
      return answer;
    }),
  );
  page.scanning.add(PHOTO);
  await settled();
  return page;
}

describe("a photo to take again", () => {
  test.each([
    ["cut_off", "retakeCutOff"],
    ["unreadable", "retakeUnreadable"],
  ] as const)("SCAN-021 a photo that is named as %s is marked with the reason", async (reason, message) => {
    const page = await marked(reason);

    expect(marks(page)).toEqual([message]);
    expect(page.scanning.photos.value[0]).toMatchObject({ tag: "retakeTag", numbers: "12", failed: false });
    expect(page.scanning.retakeNotice.value).toEqual({ message: "retakeOne", values: { count: "1" } });
  });

  test("SCAN-021 no photo is marked while none is named", async () => {
    const page = made();
    page.scanning.add(PHOTO);
    await settled();

    expect(marks(page)).toEqual([null]);
    expect(page.scanning.retakeNotice.value).toBeNull();
  });

  test("SCAN-021 several marked photos are told with their number", async () => {
    const page = await marked();
    page.scanning.add(PHOTO);
    page.named.photos = [0, 1].map((place) => ({ scanId: idOf(page, place), reason: "cut_off" }));
    await settled();

    expect(page.scanning.retakeNotice.value).toEqual({ message: "retakeSome", values: { count: "2" } });
  });

  test("SCAN-021 the next photo is the retake, and the one after it is not", async () => {
    const page = await marked();
    const first = idOf(page);
    page.scanning.open(first);

    page.scanning.retake(first);
    expect(page.scanning.opened.value).toBeNull();
    expect(page.scanning.retaking.value?.nth).toBe("1");
    page.scanning.add(PHOTO);
    expect(page.scanning.retaking.value).toBeNull();
    page.scanning.add(PHOTO);
    await settled();

    expect(page.sent.map(({ retakeOf }) => retakeOf)).toEqual([undefined, first, undefined]);
  });

  test.each([
    [
      "opens a photo",
      (page: Made) => {
        page.scanning.open(idOf(page));
      },
    ],
    [
      "gives it up",
      (page: Made) => {
        page.scanning.stopRetaking();
      },
    ],
    [
      "removes the photo",
      (page: Made) => {
        page.scanning.remove(idOf(page));
      },
    ],
    [
      "goes to another reading session",
      (page: Made) => {
        page.session.value = { ...SESSION, id: "session-2" };
      },
    ],
  ])("SCAN-021 the next photo is no retake after the reader %s", async (_name, end) => {
    const page = await marked();
    page.scanning.retake(idOf(page));

    end(page);
    expect(page.scanning.retaking.value).toBeNull();
    page.scanning.add(PHOTO);
    await settled();

    expect(page.sent.at(-1)?.retakeOf).toBeUndefined();
  });

  test("SCAN-021 the mark is gone from the retake on, and the core server decides whether it returns", async () => {
    const page = await marked();
    page.scanning.retake(idOf(page));
    page.scanning.add(PHOTO);
    expect(marks(page)).toEqual([null, null]);

    page.named.photos = null;
    await settled();
    expect(marks(page)).toEqual([null, null]);

    // The retake is bad too.
    page.named.photos = [{ scanId: idOf(page, 1), reason: "unreadable" }];
    page.scanning.wake();
    await settled();
    expect(marks(page)).toEqual([null, "retakeUnreadable"]);
  });

  test("SCAN-021 the mark returns when the retake shows no page", async () => {
    const page = await marked();
    page.answers.push(NO_PAGE);
    page.scanning.retake(idOf(page));
    page.scanning.add(PHOTO);
    expect(marks(page)).toEqual([null, null]);
    await settled();

    expect(marks(page)).toEqual(["retakeCutOff", null]);
  });

  test("SCAN-021 the mark returns when the retake is removed", async () => {
    const page = await marked();
    const named = page.named.photos;
    page.scanning.retake(idOf(page));
    page.scanning.add(PHOTO);
    page.named.photos = [];
    await settled();
    expect(marks(page)).toEqual([null, null]);

    page.named.photos = named;
    page.scanning.remove(idOf(page, 1));
    await settled();

    expect(marks(page)).toEqual(["retakeCutOff"]);
  });

  test("SCAN-021 a photo that is fine loses its mark for good, also after a reload", async () => {
    const page = await marked();
    page.scanning.open(idOf(page));

    page.scanning.accept(idOf(page));
    expect(page.scanning.opened.value).toBeNull();
    expect(marks(page)).toEqual([null]);
    expect(page.scanning.retakeNotice.value).toBeNull();

    const after = made(page.device);
    after.named.photos = page.named.photos;
    after.scanning.recount();
    await settled();
    expect(marks(after)).toEqual([null]);
  });

  test("SCAN-021 a photo without its answer shows that, and its mark once it is read", async () => {
    const page = made();
    await settled();
    page.answers.push(UNREACHABLE);
    page.scanning.add(PHOTO);
    await settled();
    // The core server stored the photo, and only its answer was lost.
    page.named.photos = [{ scanId: idOf(page), reason: "cut_off" }];
    page.scanning.recount();
    await settled();
    expect(page.scanning.photos.value[0]).toMatchObject({ tag: "failedTag", mark: null });
    expect(page.scanning.retakeNotice.value).toBeNull();

    page.scanning.wake();
    expect(page.scanning.photos.value[0]).toMatchObject({ busy: true, tag: null, mark: null });
    await settled();
    expect(marks(page)).toEqual(["retakeCutOff"]);
  });

  test("SCAN-021 a second photo that is taken before the first is encoded is no retake", async () => {
    const page = await marked();
    page.scanning.retake(idOf(page));
    const [first, second] = [page.scanning.shutter(), page.scanning.shutter()];

    first(PHOTO);
    second(PHOTO);
    await settled();

    expect(page.sent.map(({ retakeOf }) => retakeOf)).toEqual([undefined, idOf(page), undefined]);
  });

  test("SCAN-021 a camera that gives no picture keeps the retake, unless the reader ended it meanwhile", async () => {
    const page = await marked();
    page.scanning.retake(idOf(page));
    page.scanning.shutter()(null);
    expect(page.scanning.retaking.value?.id).toBe(idOf(page));

    const taken = page.scanning.shutter();
    page.scanning.stopRetaking();
    taken(null);
    expect(page.scanning.retaking.value).toBeNull();
  });

  test("SCAN-021 a mark is there again after a reload", async () => {
    const page = await marked();

    const after = made(page.device);
    after.named.photos = page.named.photos;
    after.scanning.recount();
    await settled();

    expect(marks(after)).toEqual(["retakeCutOff"]);
  });

  test("SCAN-021 a retake that was not sent is still one after a reload", async () => {
    const page = await marked();
    page.answers.push(UNREACHABLE);
    page.scanning.retake(idOf(page));
    page.scanning.add(PHOTO);
    await settled();

    const after = made(page.device);
    after.named.photos = page.named.photos;
    await settled();

    expect(after.sent).toMatchObject([{ id: idOf(page, 1), retakeOf: idOf(page) }]);
  });

  test("SCAN-021 a mark stays while the core server cannot be reached", async () => {
    const page = await marked();
    page.named.photos = null;

    page.scanning.recount();
    await settled();

    expect(marks(page)).toEqual(["retakeCutOff"]);
  });

  test("SCAN-021 a mark stays while another photo is removed", async () => {
    const page = await marked();
    page.scanning.add(PHOTO);
    await settled();
    page.named.photos = null;

    page.scanning.remove(idOf(page, 1));
    await settled();

    expect(marks(page)).toEqual(["retakeCutOff"]);
  });

  test("SCAN-025 a photo that is not used says so, until another photo is removed", async () => {
    const page = made();
    await settled();
    page.scanning.add(PHOTO);
    page.scanning.add(PHOTO);
    page.named.notUsed = [idOf(page)];
    await settled();
    const labels = (): unknown[] => page.scanning.photos.value.map(({ tag, message }) => [tag, message]);
    expect(labels()).toEqual([
      ["unusedTag", "photoNotUsed"],
      ["pageTag", "pageRead"],
    ]);
    expect(page.scanning.photos.value[0]).toMatchObject({ numbers: "12", mark: null, failed: false });
    expect(page.scanning.retakeNotice.value).toBeNull();

    // The photo that was better may be the one that goes.
    page.named.photos = null;
    page.scanning.remove(idOf(page, 1));
    expect(labels()).toEqual([["pageTag", "pageRead"]]);
    await settled();
    expect(labels()).toEqual([["pageTag", "pageRead"]]);
  });

  test("SCAN-014 a retake is taken after its photo, also when the clock went back", async () => {
    const page = await marked();
    page.clock.advance(-60_000);
    page.scanning.retake(idOf(page));
    page.scanning.add(PHOTO);
    await settled();

    const [first, second] = page.sent.map(({ takenAt }) => Date.parse(takenAt));
    expect(second).toBeGreaterThan(first ?? Infinity);
  });
});
