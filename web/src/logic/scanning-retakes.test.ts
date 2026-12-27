// The photos that the core server names to take again. A second `made` on the
// same device is the page that the browser loads after a reload.
import { signal } from "@preact/signals";
import { describe, expect, test } from "vitest";

import { fakeClock, fakePhotoScaler, fakePhotoStore, fakeScheduler, fakeUuidSource, settled } from "../test/fakes";
import type { DeviceReadingSession } from "./device-record";
import type {
  Answer,
  CodeOf,
  PhotoPage,
  PhotoPages,
  PhotoToRetake,
  RecordedReadingSession,
  ScannedPage,
  ScannedPages,
  UuidSource,
} from "./ports";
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
  const named: {
    photos: readonly PhotoToRetake[] | null;
    notUsed: readonly string[];
    pages?: readonly PhotoPages[];
  } = { photos: [], notUsed: [] };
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
                  ...(named.pages === undefined ? {} : { photoPages: named.pages }),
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

  test("SCAN-042 of several photos that are chosen after the retake was asked, only the first is the retake", async () => {
    const page = await marked();
    const first = idOf(page);
    page.scanning.retake(first);

    [PHOTO, PHOTO].forEach(page.scanning.add);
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

/** Photos that show these pages, and what the core server says of them once all are read. */
async function read(
  photos: readonly (readonly ScannedPage[])[],
  entries: readonly (readonly PhotoPage[] | undefined)[],
  { bad = [], notUsed = [] }: { readonly bad?: readonly number[]; readonly notUsed?: readonly number[] } = {},
): Promise<Made> {
  const page = made();
  await settled();
  for (const pages of photos) {
    page.answers.push({ kind: "confirmed", data: { pages } });
    page.scanning.add(PHOTO);
  }
  await settled();
  page.named.pages = entries.flatMap((pages, place) =>
    pages === undefined ? [] : [{ scanId: idOf(page, place), pages }],
  );
  page.named.photos = bad.map((place) => ({ scanId: idOf(page, place), reason: "cut_off" }));
  page.named.notUsed = notUsed.map((place) => idOf(page, place));
  page.scanning.recount();
  await settled();
  return page;
}

const SPREAD: readonly ScannedPage[] = [
  { number: 12, words: 100 },
  { number: 13, words: 90 },
];
const NUMBERLESS: readonly ScannedPage[] = [{ words: 100 }, { words: 90 }];
const LEFT_ONLY: readonly PhotoPage[] = [{ given: true, number: 12 }, { given: false, number: 13 }];
const BAD_RIGHT: readonly PhotoPage[] = [{ given: false, number: 12 }, { given: true, number: 13, reason: "cut_off" }];

const numbered = (numbers: string) => ({ message: "pageNumbered", values: { numbers } });
const LEFT = { message: "pageLeft", values: {} };
const RIGHT = { message: "pageRight", values: {} };
/** A sentence that names a page. */
const of = (message: string, page: { readonly message: string }) => ({ message, values: {}, page });

describe("what a photo gives", () => {
  test("SCAN-046 a spread that was photographed three times says which photo gives which page", async () => {
    const page = await read(
      [SPREAD, SPREAD, SPREAD],
      [[{ given: false, number: 12 }, { given: false, number: 13 }], LEFT_ONLY, BAD_RIGHT],
      { bad: [2], notUsed: [0] },
    );

    expect(page.scanning.photos.value).toMatchObject([
      { tag: "unusedTag", message: "photoNotUsed", notes: [] },
      {
        tag: "pageTag",
        numbers: "12",
        words: "100",
        notes: [of("photoUsesPage", numbered("12")), of("betterPhotoOfPage", numbered("13"))],
      },
      {
        tag: "retakeTagPages",
        tagNumbers: "13",
        numbers: "13",
        words: "90",
        notes: [
          of("photoUsesPage", numbered("13")),
          of("betterPhotoOfPage", numbered("12")),
          of("retakeCutOffPage", numbered("13")),
        ],
      },
    ]);
  });

  test("SCAN-046 a page without a number is named by its side", async () => {
    const page = await read([NUMBERLESS], [[{ given: true }, { given: false }]]);

    expect(page.scanning.photos.value[0]).toMatchObject({
      numbers: "",
      words: "100",
      notes: [of("photoUsesPage", LEFT), of("betterPhotoOfPage", RIGHT)],
    });
  });

  test.each([
    ["no entry", undefined],
    ["an entry with another number of pages", [{ given: false }]],
  ])("SCAN-046 a photo with %s shows all its pages", async (_name, entry) => {
    const page = await read([SPREAD], [entry]);

    expect(page.scanning.photos.value[0]).toMatchObject({ numbers: "12–13", words: "190", notes: [] });
  });

  test("SCAN-046 no better photo is named of a page that this photo gives in another place", async () => {
    const page = await read(
      [[{ number: 12, words: 100 }, { number: 12, words: 90 }]],
      [[{ given: true, number: 12 }, { given: false, number: 12 }]],
    );

    expect(page.scanning.photos.value[0]?.notes).toEqual([of("photoUsesPage", numbered("12"))]);
  });

  test("SCAN-046 no better photo is named of a page whose number no other photo gives", async () => {
    const page = await read([SPREAD, [{ number: 14, words: 80 }]], [LEFT_ONLY, [{ given: true, number: 14 }]]);

    expect(page.scanning.photos.value[0]?.notes).toEqual([of("photoUsesPage", numbered("12"))]);
  });

  test.each([
    ["by its number in the passage", { given: false, number: 13 }, numbered("13")],
    ["by its side where the passage has no number of it", { given: false }, RIGHT],
  ])("SCAN-046 a page with a misread number that another photo shows better is named %s", async (_how, entry, name) => {
    const page = await read(
      [
        [
          { number: 12, words: 100 },
          { number: 18, words: 90 },
        ],
        [{ number: 13, words: 95 }],
      ],
      [[{ given: true, number: 12 }, entry], [{ given: true, number: 13 }]],
    );

    expect(page.scanning.photos.value[0]?.notes).toEqual([
      of("photoUsesPage", numbered("12")),
      of("betterPhotoOfPage", name),
    ]);
  });

  test("SCAN-046 the number of the passage comes before the one of the photo", async () => {
    const page = await read([[{ words: 100 }]], [[{ given: true, number: 14 }]]);

    expect(page.scanning.photos.value[0]).toMatchObject({ tag: "pageTag", numbers: "14" });
  });

  test("SCAN-021 an unreadable page has the number that the core server tells, never the one read on the photo", async () => {
    const misread: readonly ScannedPage[] = [
      { number: 12, words: 100 },
      { number: 18, words: 90 },
    ];
    const page = await read(
      [misread],
      [[{ given: true, number: 12 }, { given: true, number: 13, reason: "unreadable" }]],
      { bad: [0] },
    );
    expect(page.scanning.photos.value[0]).toMatchObject({
      tag: "retakeTagPages",
      tagNumbers: "13",
      numbers: "12–13",
      notes: [of("retakeUnreadablePage", numbered("13"))],
    });
    expect(page.scanning.retakeNotice.value).toEqual({ message: "retakeOnePage", values: { numbers: "13" } });
  });

  test("SCAN-021 a number that the core server withdraws from both pages is not shown, and the page is named by its side", async () => {
    const page = await read(
      [
        [
          { number: 12, words: 100 },
          { number: 12, words: 90 },
        ],
      ],
      [[{ given: true }, { given: true, reason: "unreadable" }]],
      { bad: [0] },
    );

    expect(page.scanning.photos.value[0]).toMatchObject({
      tag: "retakeTag",
      numbers: "",
      notes: [of("retakeUnreadablePage", RIGHT)],
    });
    expect(page.scanning.retakeNotice.value).toEqual({ message: "retakeOne", values: { count: "1" } });
    page.scanning.retake(idOf(page));
    expect(page.scanning.viewfinderNote.value).toEqual({ message: "retakeNote", values: { number: "1" } });
  });

  const bad: PhotoPage = { given: true, reason: "unreadable" };
  test.each<readonly [string, readonly ScannedPage[], readonly PhotoPage[], string | null]>([
    ["that read no number", [{ words: 100 }], [{ given: true }], "noPageNumber"],
    ["whose number the core server withholds", [{ number: 13, words: 100 }], [bad], null],
    ["with a told number", [{ number: 13, words: 100 }], [{ ...bad, number: 13 }], "photoPages"],
    ["that read no number, with a told one", [{ words: 100 }], [{ given: true, number: 13 }], "photoPages"],
    [
      "of which a number was read on one page and none is told",
      [{ words: 100 }, { number: 13, words: 90 }],
      [{ given: true }, bad],
      null,
    ],
    [
      "that read no number on the page that counts",
      [{ words: 100 }, { number: 1, words: 90 }],
      [{ given: true }, { given: false, number: 1 }],
      "noPageNumber",
    ],
  ])("SCAN-012 the details of a photo %s tell of its page numbers", async (_which, pages, entry, line) => {
    const page = await read([pages], [entry]);

    expect(page.scanning.photos.value[0]?.pagesLine).toBe(line);
  });

  test("SCAN-046 while another photo is removed, a photo shows all its pages", async () => {
    const page = await read([SPREAD, SPREAD], [LEFT_ONLY, BAD_RIGHT]);
    page.named.photos = null;

    page.scanning.remove(idOf(page, 1));

    expect(page.scanning.photos.value[0]).toMatchObject({ numbers: "12–13", notes: [] });
  });

  test("SCAN-021 two bad pages give two sentences, and a photo that is fine keeps only its numbers", async () => {
    const page = await read(
      [SPREAD],
      [
        [
          { given: true, number: 12, reason: "unreadable" },
          { given: true, number: 13, reason: "cut_off" },
        ],
      ],
      { bad: [0] },
    );
    expect(page.scanning.photos.value[0]).toMatchObject({
      tag: "retakeTagPages",
      tagNumbers: "12–13",
      notes: [of("retakeUnreadablePage", numbered("12")), of("retakeCutOffPage", numbered("13"))],
    });

    page.scanning.accept(idOf(page));

    expect(page.scanning.photos.value[0]).toMatchObject({ tag: "pageTag", numbers: "12–13", mark: null, notes: [] });
  });

  test("SCAN-021 a retake without an answer hides the tag and the reason", async () => {
    const page = await read([SPREAD, SPREAD], [LEFT_ONLY, BAD_RIGHT], { bad: [1] });
    page.answers.push(UNREACHABLE);
    page.scanning.retake(idOf(page, 1));
    page.scanning.add(PHOTO);
    await settled();

    expect(page.scanning.photos.value[1]).toMatchObject({
      tag: "pageTag",
      mark: null,
      notes: [of("photoUsesPage", numbered("13")), of("betterPhotoOfPage", numbered("12"))],
    });
  });

  /** One photo for each list of page numbers, each page of it cut off. */
  async function cutOff(...photos: readonly (readonly (number | undefined)[])[]): Promise<Made> {
    return read(
      photos.map((numbers) => numbers.map((number) => ({ words: 1, ...(number === undefined ? {} : { number }) }))),
      photos.map((numbers) =>
        numbers.map((number) => ({
          given: true,
          reason: "cut_off" as const,
          ...(number === undefined ? {} : { number }),
        })),
      ),
      { bad: photos.map((_numbers, place) => place) },
    );
  }

  test.each([
    ["one page", [[13]], ["retakeOnePage", { numbers: "13" }], ["retakeHintPage", { numbers: "13" }]],
    ["two pages", [[15], [12]], ["retakeSomePages", { numbers: "12, 15" }], ["retakeHintPages", { numbers: "12, 15" }]],
    [
      "four pages",
      [[12, 13], [14, 15]],
      ["retakeSomePages", { numbers: "12, 13, 14, 15" }],
      ["retakeHintPages", { numbers: "12, 13, 14, 15" }],
    ],
    ["five pages", [[12, 13], [14, 15], [16]], ["retakeSome", { count: "3" }], ["retakeHint", {}]],
    ["a page without a number", [[undefined]], ["retakeOne", { count: "1" }], ["retakeHint", {}]],
    ["one page on two photos", [[13], [13]], ["retakeOnePage", { numbers: "13" }], ["retakeHintPage", { numbers: "13" }]],
  ] as const)("SCAN-021 the notice and the hint with %s", async (_name, photos, [notice, values], [hint, hinted]) => {
    const page = await cutOff(...photos);

    expect(page.scanning.retakeNotice.value).toEqual({ message: notice, values });
    expect(page.scanning.cameraNote.value).toEqual({ message: hint, values: hinted });
  });

  test("SCAN-021 the camera asks for the page to take again, and else for the photo", async () => {
    const page = await read([SPREAD], [BAD_RIGHT], { bad: [0] });
    page.scanning.retake(idOf(page));
    expect(page.scanning.viewfinderNote.value).toEqual(of("retakeNotePage", numbered("13")));

    const plain = await marked();
    plain.scanning.retake(idOf(plain));
    expect(plain.scanning.viewfinderNote.value).toEqual({ message: "retakeNote", values: { number: "1" } });
  });
});
