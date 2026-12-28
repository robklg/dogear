// A region of a photo that a reader selects: the photo that replaces the one
// that it was cut from.
import { describe, expect, test } from "vitest";

import { fakePhotoScaler, settled } from "../test/fakes";
import type { PhotoScaler } from "./ports";
import {
  HALF,
  idAt,
  keptDevice,
  later,
  LEFT,
  madeScanning,
  PHOTO,
  read,
  refused,
  SESSION,
  SIDEWAYS,
  UNREACHABLE,
  UPRIGHT,
  useLeftHalf,
  withPhoto,
  type MadeScanning,
  type ScanAnswer,
} from "../test/scanning";

/** A scaler that holds back what it is asked for from `hold` until `release`. */
function heldCut() {
  const fake = fakePhotoScaler();
  let held = later<undefined>();
  held.give(undefined);
  const scaler: PhotoScaler = {
    scale: async (image, part) => {
      await held.answer;
      return fake.scale(image, part);
    },
  };
  return {
    scaler,
    hold: () => {
      held = later<undefined>();
    },
    release: () => {
      held.give(undefined);
    },
  };
}

function thumbnails({ scanning }: MadeScanning): string[] {
  return scanning.photos.value.map((photo) => photo.thumbnailId);
}

/** A photo that the core server read, and a region of it that waits for its answer. */
async function regionOnItsWay(): Promise<MadeScanning & { readonly region: ReturnType<typeof later<ScanAnswer>> }> {
  const page = await withPhoto();
  const region = later<ScanAnswer>();
  page.answers.push(region.answer);
  await useLeftHalf(page);
  return { ...page, region };
}

describe("a region of a photo", () => {
  test("SCAN-051 a photo is sent without a question before it", async () => {
    const page = await withPhoto();

    expect(page.sent).toHaveLength(1);
    expect(page.scanning.selecting.selected.value).toBeNull();
  });

  test("SCAN-052 goes out as a new photo with the moment and the retake of the old one, in its thumbnail", async () => {
    const page = await withPhoto();
    page.scanning.retake(idAt(page));
    page.scanning.add(PHOTO);
    await settled();
    const thumbnail = thumbnails(page)[1];
    const retake = page.sent[1];
    await useLeftHalf(page, 1);

    expect(page.sent).toHaveLength(3);
    expect(page.sent[2]).toMatchObject({ takenAt: retake?.takenAt, retakeOf: retake?.retakeOf });
    expect(page.sent[2]?.id).not.toBe(retake?.id);
    expect(thumbnails(page)).toEqual([expect.anything(), thumbnail]);
    expect(page.scaler.parts.at(-1)).toEqual({ quarters: 0, region: HALF });
  });

  test("SCAN-053 the old photo is removed only after the region is read", async () => {
    const page = await regionOnItsWay();
    const old = page.sent[0]?.id;

    expect(page.scanning.photos.value).toHaveLength(1);
    expect(page.removed).toEqual([]);
    page.region.give(UPRIGHT);
    await settled();

    expect(page.removed).toEqual([old]);
    expect(page.scanning.photos.value).toHaveLength(1);
    expect(page.device.store.records.size).toBe(1);
  });

  test.each([["scans_too_many"], ["page_not_recognised"]] as const)(
    "SCAN-053 SCAN-052 a region that is refused with %s leaves the photo shown, counted and not removed",
    async (code) => {
      const page = await regionOnItsWay();
      const thumbnail = thumbnails(page)[0];

      page.region.give(refused(code));
      await settled();

      expect(page.scanning.photos.value.map((photo) => photo.failed)).toEqual([false, true]);
      expect(thumbnails(page)).toEqual([thumbnail, idAt(page, 1)]);
      expect(page.scanning.pages.value).toBe(1);
      expect(page.removed).toEqual([]);
    },
  );

  test("SCAN-052 the opened photo is the region while it replaces the photo, and the photo again when it is refused", async () => {
    const page = await withPhoto();
    const old = idAt(page);
    const region = later<ScanAnswer>();
    page.answers.push(region.answer);
    page.scanning.open(old);
    page.scanning.selecting.start(old);
    page.scanning.selecting.moveCorner("bottomRight", 0.5, 1);
    page.scanning.selecting.use();
    await settled();
    page.scanning.open(idAt(page));
    expect(page.scanning.opened.value?.id).not.toBe(old);

    region.give(refused("page_not_recognised"));
    await settled();

    expect(page.scanning.opened.value?.id).toBe(old);
  });

  test("SCAN-053 without a connection the photo stays, and the region is sent later", async () => {
    const page = await withPhoto();
    page.answers.push(UNREACHABLE);
    await useLeftHalf(page);

    expect(page.scanning.photos.value.map((photo) => photo.message)).toEqual(["pageNotSent"]);
    expect(page.removed).toEqual([]);
    page.scanning.wake();
    await settled();

    expect(page.removed).toEqual([page.sent[0]?.id]);
    expect(page.sent).toHaveLength(3);
  });

  test("SCAN-053 a photo that is still on its way is removed at once, and its late answer brings no page back", async () => {
    const page = madeScanning(keptDevice());
    await settled();
    const first = later<ScanAnswer>();
    page.answers.push(first.answer);
    page.scanning.add(PHOTO);
    await settled();
    const old = idAt(page);
    await useLeftHalf(page);
    first.give(UPRIGHT);
    await settled();

    expect(page.removed).toEqual([old]);
    expect(page.scanning.photos.value).toHaveLength(1);
    expect(idAt(page)).not.toBe(old);
  });

  test.each([
    ["a photo", [], 1],
    ["a turned photo", [SIDEWAYS], 2],
  ] as const)(
    "SCAN-053 %s that is read while its region is cut stays until the region is read",
    async (_name, before, sends) => {
      const cut = heldCut();
      const page = madeScanning(keptDevice(), { scaler: cut.scaler });
      await settled();
      const base = later<ScanAnswer>();
      page.answers.push(...before, base.answer, refused("page_not_recognised"));
      page.scanning.add(PHOTO);
      await settled();
      cut.hold();
      await useLeftHalf(page);
      base.give(UPRIGHT);
      await settled();
      cut.release();
      await settled();

      expect(page.sent).toHaveLength(sends + 1);
      expect(page.removed).toEqual(page.sent.slice(0, sends - 1).map(({ id }) => id));
      expect(page.scanning.photos.value.map((photo) => photo.failed)).toEqual([false, true]);
      expect(idAt(page)).toBe(page.sent[sends - 1]?.id);
    },
  );

  test("SCAN-053 a photo that was never sent is removed at once", async () => {
    const page = await withPhoto(UNREACHABLE);
    const old = idAt(page);
    await useLeftHalf(page);

    expect(page.removed).toEqual([old]);
    expect(page.scanning.photos.value).toHaveLength(1);
  });

  test("SCAN-053 the reading session waits from the use of the part until the removal is answered", async () => {
    const page = await withPhoto();
    const answer = later<{ readonly kind: "confirmed"; readonly data: undefined }>();
    const region = later<ScanAnswer>();
    const seen: boolean[] = [];
    let isUsed = false;
    page.scanning.waitingSessions.subscribe((sessions) => {
      if (isUsed) {
        seen.push(sessions?.has(SESSION.kind === "none" ? "" : SESSION.id) === true);
      }
    });
    page.answers.push(region.answer);
    page.removals.push(answer.answer);
    page.scanning.selecting.start(idAt(page));
    page.scanning.selecting.moveCorner("bottomRight", 0.5, 1);

    isUsed = true;
    page.scanning.selecting.use();
    await settled();
    region.give(UPRIGHT);
    await settled();

    expect(seen.length).toBeGreaterThan(0);
    expect(seen.every(Boolean)).toBe(true);
    answer.give({ kind: "confirmed", data: undefined });
    await settled();
    expect(page.scanning.waitingSessions.value?.size).toBe(0);
  });

  test("SCAN-053 DEVICE-025 a reload before the answer to the region ends with the region only", async () => {
    const page = await withPhoto();
    page.answers.push(later<ScanAnswer>().answer);
    await useLeftHalf(page);

    const next = madeScanning(page.device);
    await settled();

    expect(next.scanning.photos.value).toHaveLength(1);
    expect(next.sent.map(({ id }) => id)).toEqual([idAt(next)]);
    expect(next.removed).toEqual([page.sent[0]?.id]);
    next.scanning.selecting.start(idAt(next));
    expect(next.scanning.selecting.selected.value?.region).toEqual(HALF);
  });

  test("SCAN-053 a reload between the answer and the removal ends with the region only", async () => {
    const page = await withPhoto();
    page.removals.push(UNREACHABLE);
    await useLeftHalf(page);
    expect(page.removed).toHaveLength(1);

    const next = madeScanning(page.device);
    await settled();

    expect(next.scanning.photos.value).toHaveLength(1);
    expect(next.removed).toEqual([page.sent[0]?.id]);
    expect(next.sent).toEqual([]);
  });

  test("SCAN-053 leaving the reading session before the answer to the region still removes the photo", async () => {
    const page = await regionOnItsWay();
    page.session.value = LEFT;
    page.region.give(UPRIGHT);
    await settled();

    expect(page.removed).toEqual([page.sent[0]?.id]);
    expect([...page.device.store.records.keys()]).toEqual([]);
  });

  test("SCAN-052 removing the photo while its region is on its way removes both", async () => {
    const page = await regionOnItsWay();
    const [old, region] = page.sent.map(({ id }) => id);

    page.scanning.remove(idAt(page));
    page.region.give(UPRIGHT);
    await settled();

    expect(page.scanning.photos.value).toEqual([]);
    expect(page.removed).toContain(old);
    expect(page.removed).toContain(region);
  });

  test("SCAN-054 SCAN-021 a region that is named as cut off has no mark", async () => {
    const page = await withPhoto();
    await useLeftHalf(page);
    page.named.current = { toRetake: [{ scanId: idAt(page), reason: "cut_off" }] };
    page.scanning.recount();
    await settled();

    expect(page.scanning.photos.value[0]).toMatchObject({ mark: null, notes: [] });
    expect(page.scanning.retakeNotice.value).toBeNull();
    expect(page.scanning.cameraNote.value).toBeNull();
  });

  test("SCAN-054 SCAN-021 a region that is named as unreadable is marked, also beside a page that is cut off", async () => {
    const page = await withPhoto();
    page.answers.push(read({ number: 12, words: 100 }, { number: 13, words: 100 }));
    await useLeftHalf(page);
    page.named.current = {
      toRetake: [{ scanId: idAt(page), reason: "cut_off" }],
      pages: [
        {
          scanId: idAt(page),
          pages: [
            { given: true, number: 12, reason: "cut_off" },
            { given: true, number: 13, reason: "unreadable" },
          ],
        },
      ],
    };
    page.scanning.recount();
    await settled();

    expect(page.scanning.photos.value[0]).toMatchObject({ mark: "retakeUnreadable", toRetake: [13] });
    expect(page.scanning.photos.value[0]?.notes.map(({ message }) => message)).toEqual(["retakeUnreadablePage"]);
  });

  test("SCAN-054 SCAN-021 a turned whole photo that is cut off keeps its mark", async () => {
    const page = await withPhoto();
    page.scanning.selecting.start(idAt(page));
    page.scanning.selecting.turn();
    page.scanning.selecting.use();
    await settled();
    page.named.current = { toRetake: [{ scanId: idAt(page), reason: "cut_off" }] };
    page.scanning.recount();
    await settled();

    expect(page.scanning.photos.value[0]?.mark).toBe("retakeCutOff");
  });
});
