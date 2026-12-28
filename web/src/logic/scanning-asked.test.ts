// What the device keeps of a photo that the camera asked for, and the last page
// that was read.
import { describe, expect, test } from "vitest";

import { settled } from "../test/fakes";
import {
  idAt,
  keptDevice,
  madeScanning,
  PHOTO,
  read,
  refused,
  SIDEWAYS,
  UNREACHABLE,
  useLeftHalf,
  withPhoto,
  type MadeScanning,
  type ScanAnswer,
} from "../test/scanning";

const NOT_A_PAGE = refused("page_not_recognised");

/** The page that the browser loads after a reload, once it has read the stored photos and asked for the count. */
async function reloaded(page: MadeScanning): Promise<MadeScanning> {
  const next = madeScanning(page.device);
  await settled();
  next.scanning.recount();
  await settled();
  return next;
}

const shown = (page: MadeScanning) =>
  page.scanning.photos.value.map(({ needsRetake, mayAsk }) => ({ needsRetake, mayAsk }));

const ASKABLE = { needsRetake: true, mayAsk: true };
const ASKED = { needsRetake: true, mayAsk: false };
const NEITHER = { needsRetake: false, mayAsk: false };

describe("a photo that can be asked for", () => {
  test.each<[string, ScanAnswer]>([
    ["a photo without a page", NOT_A_PAGE],
    ["a photo that the core server cannot read", refused("page_photo_malformed")],
  ])("SCAN-060 %s is better taken again, until it was asked", async (_name, answer) => {
    const page = await withPhoto(answer);
    expect(shown(page)).toEqual([ASKABLE]);

    page.scanning.markAsked(idAt(page));
    await settled();

    expect(shown(page)).toEqual([ASKED]);
    expect(shown(await reloaded(page))).toEqual([ASKED]);
  });

  test("SCAN-060 a photo that the core server names is better taken again", async () => {
    const page = await withPhoto();
    expect(shown(page)).toEqual([NEITHER]);

    page.named.current = { toRetake: [{ scanId: idAt(page), reason: "cut_off" }] };
    page.scanning.recount();
    await settled();

    expect(shown(page)).toEqual([ASKABLE]);
  });

  test("SCAN-060 a refusal that another photo does not help is not asked for", async () => {
    const page = await withPhoto(refused("scans_too_many"));

    expect(shown(page)).toEqual([NEITHER]);
  });

  test("SCAN-060 a refused region of a photo that still shows is not asked for, and one of a refused photo is", async () => {
    const page = await withPhoto();
    page.answers.push(NOT_A_PAGE);
    await useLeftHalf(page);
    expect(shown(page)).toEqual([NEITHER, NEITHER]);

    const other = await withPhoto(NOT_A_PAGE);
    other.answers.push(NOT_A_PAGE);
    await useLeftHalf(other);

    expect(shown(other)).toEqual([ASKABLE]);
  });
});

describe("the mark that a photo was asked for", () => {
  test("DEVICE-026 a record without it reads as not asked, and one of a retake as asked", async () => {
    const page = await withPhoto(NOT_A_PAGE);
    const record = [...page.device.store.records.values()][0];
    if (record?.kind !== "photo") {
      throw new Error("The store holds no photo.");
    }
    expect(record.asked).toBeUndefined();
    await page.device.store.put({ ...record, id: "photo-old", retakeOf: "gone" });

    const next = await reloaded(page);

    expect(shown(next)).toEqual([ASKABLE, ASKED]);
  });

  test("DEVICE-026 SCAN-060 a region and a turned photo of an asked photo are not asked for", async () => {
    const page = await withPhoto();
    page.scanning.markAsked(idAt(page));
    page.answers.push(NOT_A_PAGE);
    await useLeftHalf(page);

    const records = [...page.device.store.records.values()];
    expect(records.map((record) => record.kind === "photo" && record.asked)).toEqual([true, true]);
    expect(page.scanning.photos.value.filter((photo) => photo.mayAsk)).toEqual([]);

    const turned = await withPhoto(SIDEWAYS, { turning: "itself" });
    expect(turned.scanning.photos.value.every((photo) => !photo.mayAsk)).toBe(true);
  });

  test("DEVICE-026 SCAN-060 a photo that is taken in place of another one has it from the start", async () => {
    const page = await withPhoto();
    page.scanning.retake(idAt(page));
    page.answers.push(UNREACHABLE);
    page.scanning.add(PHOTO);
    await settled();

    const records = [...page.device.store.records.values()];
    expect(records.map((record) => record.kind === "photo" && record.asked)).toEqual([undefined, true]);
  });

  test.each<[string, ScanAnswer]>([
    ["a photo without a page", NOT_A_PAGE],
    ["a photo that the core server cannot read", refused("page_photo_malformed")],
  ])("SCAN-060 the photo in place of %s is no retake of it, and the refused one goes", async (_name, answer) => {
    const page = await withPhoto(answer);
    const first = idAt(page);
    page.scanning.retake(first);
    page.answers.push(NOT_A_PAGE);

    page.scanning.shutter()(PHOTO);
    await settled();

    expect(page.sent.map(({ retakeOf }) => retakeOf)).toEqual([undefined, undefined]);
    expect(page.scanning.photos.value.map(({ id }) => id)).not.toContain(first);
    expect(page.removed).toEqual([]);
    expect(shown(page)).toEqual([ASKED]);
    expect(shown(await reloaded(page))).toEqual([ASKED]);
  });

  test("SCAN-060 a camera that gives no picture leaves the refused photo to be taken again", async () => {
    const page = await withPhoto(NOT_A_PAGE);
    const first = idAt(page);
    page.scanning.retake(first);

    page.scanning.shutter()(null);
    await settled();

    expect(page.scanning.photos.value.map(({ id }) => id)).toEqual([first]);
    expect(page.scanning.retaking.value?.id).toBe(first);
  });
});

describe("the last page that was read", () => {
  const spread = read({ number: 14, words: 100 }, { number: 15, words: 100 });

  async function taken(...answers: ScanAnswer[]): Promise<MadeScanning> {
    const page = madeScanning(keptDevice());
    await settled();
    for (const answer of answers) {
      page.answers.push(answer);
      page.scanning.add(PHOTO);
      await settled();
    }
    return page;
  }

  test.each<[string, ScanAnswer[], number]>([
    ["one page", [read({ number: 12, words: 200 })], 12],
    ["a spread", [spread], 15],
    ["photos out of order", [spread, read({ number: 3, words: 100 })], 15],
  ])("SCAN-061 is the highest number of %s", async (_name, answers, last) => {
    const page = await taken(...answers);

    expect(page.scanning.lastPage.value).toBe(last);
  });

  test("SCAN-061 is not known without a number, or while a photo or a removal waits", async () => {
    expect((await taken(read({ words: 200 }))).scanning.lastPage.value).toBeNull();
    expect((await taken(spread, UNREACHABLE)).scanning.lastPage.value).toBeNull();

    const page = await taken(spread);
    page.removals.push(UNREACHABLE);
    page.scanning.remove(idAt(page));
    await settled();

    expect(page.scanning.lastPage.value).toBeNull();
  });

  test("SCAN-061 is held back by no refused photo", async () => {
    const page = await taken(spread, NOT_A_PAGE);

    expect(page.scanning.lastPage.value).toBe(15);
  });

  test("SCAN-061 counts the told pages of other devices, and no number that is not told", async () => {
    const page = await taken(spread);
    page.named.current = {
      toRetake: [],
      pages: [
        { scanId: idAt(page), pages: [{ given: true }, { number: 15, given: true }] },
        { scanId: "another-device", pages: [{ number: 9, given: true }] },
      ],
    };
    page.scanning.recount();
    await settled();
    expect(page.scanning.lastPage.value).toBe(15);

    page.named.current = {
      toRetake: [],
      pages: [
        { scanId: idAt(page), pages: [{ given: true }, { given: true }] },
        { scanId: "another-device", pages: [{ number: 9, given: true }] },
      ],
    };
    page.scanning.recount();
    await settled();

    expect(page.scanning.lastPage.value).toBe(9);
  });

  test("SCAN-044 the photos of the device are not known before the store answers", async () => {
    const page = madeScanning(keptDevice());
    expect(page.scanning.settled.value).toBe(false);

    await settled();

    expect(page.scanning.settled.value).toBe(true);
  });
});
