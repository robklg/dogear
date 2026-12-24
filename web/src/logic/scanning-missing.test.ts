// The pages that the core server names as missing, and what the reader is told.
// A second `made` on the same device is the page that the browser loads after a reload.
import { signal } from "@preact/signals";
import { describe, expect, test } from "vitest";

import { en } from "../messages/en";
import { fill } from "../messages";
import { fakeClock, fakePhotoScaler, fakePhotoStore, fakeScheduler, fakeUuidSource, settled } from "../test/fakes";
import {
  acceptMissing,
  emptyRecord,
  parseStoredRecord,
  readingSessionOf,
  startReading,
  stopReading,
  storedForm,
  type DeviceReadingSession,
  type DeviceRecord,
} from "./device-record";
import { missingNoticeOf, withGaps } from "./missing-pages";
import type {
  Answer,
  CodeOf,
  MissingBetweenPhotos,
  MissingPages,
  MissingPlace,
  RecordedReadingSession,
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
const UNREACHABLE = { kind: "unreachable" } as const;

const ONE: MissingPages = { after: 12, before: 14, count: 1 };

interface Device {
  readonly store: ReturnType<typeof fakePhotoStore>;
  readonly newId: UuidSource;
}

function made({ store, newId }: Device = { store: fakePhotoStore(), newId: fakeUuidSource() }) {
  const session = signal<DeviceReadingSession>(SESSION);
  const answers: (ScanAnswer | Promise<ScanAnswer>)[] = [];
  // What the core server names from now on, or null while it cannot be reached.
  const named: { missing: readonly MissingPages[] | null; between: readonly MissingBetweenPhotos[] } = {
    missing: [],
    between: [],
  };
  const scanning = createScanning({
    scheduler: fakeScheduler(),
    api: {
      getReadingSession: async (): Promise<Answer<RecordedReadingSession>> =>
        Promise.resolve(
          named.missing === null
            ? UNREACHABLE
            : {
                kind: "confirmed",
                data: {
                  state: "awaiting_summary",
                  wordsRead: 200,
                  pagesRead: 1,
                  missingPages: named.missing,
                  missingBetweenPhotos: named.between,
                },
              },
        ),
      scanPages: async () => Promise.resolve(answers.shift() ?? PAGE),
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
    clock: fakeClock(),
    account: signal<string | null>("account-1"),
    sender: signal<string | null>("account-1"),
    onNotSignedIn: () => undefined,
  });
  return { device: { store, newId }, scanning, session, answers, named };
}

/** A page with one photo, after which the core server names these missing pages. */
async function withMissing(missing: readonly MissingPages[]) {
  const page = made();
  await settled();
  page.named.missing = missing;
  page.scanning.add(PHOTO);
  await settled();
  return page;
}

function sentence({ scanning }: ReturnType<typeof made>): string | null {
  const notice = scanning.missingNotice.value;
  return notice === null ? null : fill(en[notice.message], notice.values);
}

describe("missing pages", () => {
  test.each([
    ["one page", [ONE], "Page 13 seems to be missing."],
    ["two pages", [{ after: 12, before: 15, count: 2 }], "Pages 13 and 14 seem to be missing."],
    ["an uncertain number", [{ after: 11, before: 14, count: 1 }], "A page between 11 and 14 seems to be missing."],
    ["two uncertain ones", [{ after: 11, before: 15, count: 2 }], "2 pages seem to be missing."],
    ["two places", [ONE, { after: 20, before: 22, count: 1 }], "Pages 13 and 21 seem to be missing."],
    [
      "three pages",
      [ONE, { after: 20, before: 23, count: 2 }],
      "Pages 13, 21 and 22 seem to be missing.",
    ],
    [
      "four pages",
      [
        { after: 12, before: 15, count: 2 },
        { after: 20, before: 23, count: 2 },
      ],
      "Pages 13, 14, 21 and 22 seem to be missing.",
    ],
    [
      "five pages",
      [
        { after: 12, before: 15, count: 2 },
        { after: 20, before: 23, count: 2 },
        { after: 30, before: 32, count: 1 },
      ],
      "5 pages seem to be missing.",
    ],
  ])("SCAN-028 %s reads as one sentence", async (_name, missing, expected) => {
    expect(sentence(await withMissing(missing))).toBe(expected);
  });

  test("SCAN-028 nothing is said while a photo waits for its answer", async () => {
    const page = await withMissing([ONE]);
    let answer: (value: ScanAnswer) => void = () => undefined;
    page.answers.push(
      new Promise<ScanAnswer>((resolve) => {
        answer = resolve;
      }),
    );

    page.scanning.add(PHOTO);
    await settled();
    expect(sentence(page)).toBeNull();

    answer({ kind: "rejected", code: "page_not_recognised" });
    await settled();
    expect(sentence(page)).toBe("Page 13 seems to be missing.");
  });

  test("SCAN-028 nothing is said while a photo is unsent", async () => {
    const page = await withMissing([ONE]);
    page.answers.push(UNREACHABLE);

    page.scanning.add(PHOTO);
    await settled();

    expect(sentence(page)).toBeNull();
  });

  test("SCAN-028 nothing is said while a photo is removed", async () => {
    const page = await withMissing([ONE]);

    page.scanning.remove(page.scanning.photos.value[0]?.id ?? "");
    expect(sentence(page)).toBeNull();
  });

  test("SCAN-028 the sentence stays while the core server cannot be asked", async () => {
    const page = await withMissing([ONE]);

    page.named.missing = null;
    page.scanning.recount();
    await settled();

    expect(sentence(page)).toBe("Page 13 seems to be missing.");
  });

  test("SCAN-028 missing pages that the reader called fine are not told again", async () => {
    const page = await withMissing([ONE, { after: 20, before: 22, count: 1 }]);

    page.session.value = { ...SESSION, fineMissing: [{ after: 12, before: 15, count: 2 }] };

    expect(sentence(page)).toBe("Page 21 seems to be missing.");
    page.session.value = { ...SESSION, fineMissing: [ONE, { after: 20, before: 22, count: 1 }] };
    expect(sentence(page)).toBeNull();
  });
});

describe("the place of missing pages among the photos", () => {
  const places = (photos: readonly (readonly number[])[], ...missing: readonly MissingPages[]): string[] =>
    withGaps(
      photos.map((numbers, index) => ({ id: String.fromCharCode(97 + index), numbers, isUsed: true })),
      missing,
    ).map((item) => (typeof item === "string" ? item : `?${item.label}`));

  test.each([
    ["after the photo of the page before", [[12], [14]], ONE, ["a", "?13", "b"]],
    ["after that photo, also in another order", [[14], [12]], ONE, ["a", "b", "?13"]],
    ["after the photo that shows the number before the uncertain one", [[11], [14]], ONE, ["a", "?13", "b"]],
    ["before the photo of the page after, without one before", [[], [14]], ONE, ["a", "?13", "b"]],
    ["at the end without either", [[], []], ONE, ["a", "b", "?13"]],
  ])("SCAN-028 stands %s", (_name, photos, missing, expected) => {
    expect(places(photos, missing)).toEqual(expected);
  });

  test("SCAN-028 shows the numbers, or none where they are not certain", () => {
    expect(places([[12], [15]], { after: 12, before: 15, count: 2 })).toEqual(["a", "?13–14", "b"]);
    expect(places([[11], [14]], { after: 11, before: 14, count: 1 })).toEqual(["a", "?", "b"]);
  });

  test("SCAN-028 passes over a photo that is not used", () => {
    const photos = [
      { id: "a", numbers: [12], isUsed: true },
      { id: "b", numbers: [14], isUsed: true },
      { id: "c", numbers: [12], isUsed: false },
    ];

    expect(withGaps(photos, [ONE]).map((item) => (typeof item === "string" ? item : "?"))).toEqual(["a", "?", "b", "c"]);
  });

  test.each([
    ["one page", ONE, "Take a photo of page 13."],
    ["two pages", { after: 12, before: 15, count: 2 }, "Take photos of pages 13–14."],
    ["an uncertain number", { after: 11, before: 14, count: 1 }, "Take a photo of the missing page."],
  ])("SCAN-028 asks for the photo of %s until it is taken or given up", async (_name, place, asked) => {
    const page = await withMissing([place]);
    const note = (): string | null => {
      const wanted = page.scanning.viewfinderNote.value;
      return wanted === null ? null : fill(en[wanted.message], wanted.values);
    };
    const gap = `gap-${String(place.after)}-${String(place.before)}`;

    page.scanning.takeMissing(gap);
    expect(note()).toBe(asked);
    page.scanning.stopRetaking();
    expect(note()).toBeNull();

    page.scanning.takeMissing(gap);
    // The camera gave no picture: the photo is still to be taken.
    page.scanning.shutter()(null);
    expect(note()).toBe(asked);
    page.scanning.add(PHOTO);
    expect(note()).toBeNull();
  });

  test("SCAN-028 the row of photos holds them, and a place that is called fine none", async () => {
    const page = await withMissing([ONE]);

    expect(page.scanning.strip.value.map((item) => item.kind)).toEqual(["photo", "gap"]);

    page.session.value = { ...SESSION, fineMissing: [ONE] };
    expect(page.scanning.strip.value.map((item) => item.kind)).toEqual(["photo"]);
  });
});

describe("missing pages in a book without page numbers", () => {
  const BETWEEN: MissingBetweenPhotos = { afterScanId: "a", beforeScanId: "b" };
  const LATER: MissingBetweenPhotos = { afterScanId: "b", beforeScanId: "c" };

  /** What the reader is told, and the row of three photos without numbers. */
  function told(missing: readonly MissingPlace[], fine: readonly MissingPlace[] = []) {
    const notice = missingNoticeOf(missing, fine);
    const photos = ["a", "b", "c"].map((id) => ({ id, numbers: [], isUsed: true }));
    return {
      sentence: notice === null ? null : fill(en[notice.message], notice.values),
      row: withGaps(photos, notice?.places ?? []).map((item) => (typeof item === "string" ? item : `?${item.label}`)),
    };
  }

  test("SCAN-028 one place stands after its photo and reads as one sentence", () => {
    expect(told([BETWEEN])).toEqual({
      sentence: "A page seems to be missing between two photos.",
      row: ["a", "?", "b", "c"],
    });
  });

  test("SCAN-028 several places are counted, not their pages", () => {
    const sentence = "Pages seem to be missing in 2 places.";

    expect(told([BETWEEN, LATER])).toEqual({ sentence, row: ["a", "?", "b", "?", "c"] });
    expect(told([ONE, BETWEEN]).sentence).toBe(sentence);
  });

  test.each([
    ["before the photo after it", { afterScanId: "elsewhere", beforeScanId: "b" }, ["a", "?", "b", "c"]],
    ["at the end", { afterScanId: "elsewhere", beforeScanId: "other" }, ["a", "b", "c", "?"]],
  ])("SCAN-028 stands %s where the device does not have its photo", (_name, place, row) => {
    expect(told([place]).row).toEqual(row);
  });

  test("SCAN-028 a place that is called fine is not told again, and another one is", () => {
    expect(told([BETWEEN], [BETWEEN])).toEqual({ sentence: null, row: ["a", "b", "c"] });
    expect(told([BETWEEN, LATER], [BETWEEN]).row).toEqual(["a", "b", "?", "c"]);
  });

  test("SCAN-028 what the core server names reaches the reader, until it is called fine", async () => {
    const page = made();
    await settled();
    page.scanning.add(PHOTO);
    await settled();
    const place = { afterScanId: page.scanning.photos.value[0]?.id ?? "", beforeScanId: "elsewhere" };
    page.named.between = [place];
    page.scanning.recount();
    await settled();

    expect(sentence(page)).toBe("A page seems to be missing between two photos.");
    expect(page.scanning.strip.value.map((item) => item.kind)).toEqual(["photo", "gap"]);
    page.scanning.takeMissing(page.scanning.strip.value.flatMap((item) => (item.kind === "gap" ? [item.gap.id] : []))[0] ?? "");
    expect(page.scanning.viewfinderNote.value?.message).toBe("missingTakeUnnamed");

    page.session.value = { ...SESSION, fineBetweenPhotos: [place] };
    expect(sentence(page)).toBeNull();
  });

  test("SCAN-028 those that are called fine are kept beside those between page numbers", () => {
    const started = startReading(emptyRecord("account-1"), "session-1", "book-1", 0);
    const record = acceptMissing(acceptMissing(stopReading(started, 1000), [BETWEEN]), [ONE, LATER]);

    const restored = parseStoredRecord(storedForm({ record, changedAt: 7 }), "account-1");

    expect(restored?.record).toEqual(record);
    expect(readingSessionOf(record)).toMatchObject({ fineMissing: [ONE], fineBetweenPhotos: [BETWEEN, LATER] });
  });
});

describe("the missing pages that a reader called fine", () => {
  const stopped = (record: DeviceRecord): DeviceRecord =>
    stopReading(startReading(record, "session-1", "book-1", 0), 1000);

  test("SCAN-028 are kept by the device for that reading session", () => {
    const record = acceptMissing(stopped(emptyRecord("account-1")), [ONE]);
    const stored = storedForm({ record, changedAt: 7 });

    const restored = parseStoredRecord(stored, "account-1");

    expect(restored?.record).toEqual(record);
    expect(restored && readingSessionOf(restored.record)).toMatchObject({ fineMissing: [ONE] });
  });

  test("SCAN-028 none are read from a record without them", () => {
    const record = stopped(emptyRecord("account-1"));

    const shown = readingSessionOf(parseStoredRecord(record, "account-1")?.record ?? emptyRecord("account-1"));

    expect(shown).not.toHaveProperty("fineMissing");
  });

  test("SCAN-028 add to those of before", () => {
    const more = { after: 20, before: 22, count: 1 };
    const record = acceptMissing(acceptMissing(stopped(emptyRecord("account-1")), [ONE]), [more]);

    expect(readingSessionOf(record)).toMatchObject({ fineMissing: [ONE, more] });
  });
});
