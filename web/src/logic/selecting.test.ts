// What a reader selects of a photo.
import { describe, expect, test } from "vitest";

import { fakePhotoScaler, settled } from "../test/fakes";
import {
  HALF,
  idAt,
  keptDevice,
  later,
  madeScanning,
  PHOTO,
  SIDEWAYS,
  UPRIGHT,
  useLeftHalf,
  withPhoto,
  type ScanAnswer,
} from "../test/scanning";
import { WHOLE } from "./photo-part";
import type { Photo, PhotoScaler } from "./ports";

describe("the selection of a part of a photo", () => {
  test("SCAN-051 starts with the whole photo, and with the earlier region of a photo that has one", async () => {
    const page = await withPhoto();

    page.scanning.selecting.start(idAt(page));
    expect(page.scanning.selecting.selected.value).toMatchObject({ region: WHOLE });
    expect(page.scanning.selecting.selected.value?.picture).not.toBeNull();
    page.scanning.selecting.cancel();
    await useLeftHalf(page);
    page.scanning.selecting.start(idAt(page));

    expect(page.scanning.selecting.selected.value).toMatchObject({ region: HALF });
  });

  test("SCAN-051 shows the latest of two quick turns", async () => {
    const turns: ReturnType<typeof later<Photo | null>>[] = [];
    const inner = fakePhotoScaler();
    const scaler: PhotoScaler = {
      scale: async (image, part) => {
        if (part === undefined) {
          return inner.scale(image);
        }
        const turn = later<Photo | null>();
        turns.push(turn);
        return turn.answer;
      },
    };
    const page = await withPhoto(UPRIGHT, { scaler });
    page.scanning.selecting.start(idAt(page));

    page.scanning.selecting.turn();
    page.scanning.selecting.turn();
    turns[1]?.give({ bytes: new Uint8Array([2]), mediaType: "image/jpeg" });
    await settled();
    turns[0]?.give({ bytes: new Uint8Array([1, 1, 1]), mediaType: "image/jpeg" });
    await settled();

    expect(page.scanning.selecting.selected.value?.picture?.size).toBe(1);
  });

  test("SCAN-051 a turn takes the region with it", async () => {
    const page = await withPhoto();
    page.scanning.selecting.start(idAt(page));
    page.scanning.selecting.moveCorner("bottomRight", 0.5, 1);

    page.scanning.selecting.turn();

    expect(page.scanning.selecting.selected.value?.region).toEqual({ left: 0, top: 0, width: 1, height: 0.5 });
  });

  test("SCAN-051 Cancel sends nothing", async () => {
    const page = await withPhoto();
    page.scanning.open(idAt(page));
    page.scanning.selecting.start(idAt(page));
    page.scanning.selecting.moveCorner("bottomRight", 0.5, 1);

    page.scanning.selecting.cancel();
    await settled();

    expect(page.scanning.selecting.selected.value).toBeNull();
    expect(page.scanning.opened.value).toBeNull();
    expect(page.sent).toHaveLength(1);
  });

  test("SCAN-052 using the part with nothing changed sends nothing", async () => {
    const page = await withPhoto();
    page.scanning.open(idAt(page));
    page.scanning.selecting.start(idAt(page));

    page.scanning.selecting.use();
    await settled();

    expect(page.scanning.opened.value).toBeNull();
    expect(page.sent).toHaveLength(1);
    expect(page.removed).toEqual([]);
  });

  test("SCAN-056 using the proposed turn alone sends the turned photo", async () => {
    const page = await withPhoto(SIDEWAYS, { turning: "reader" });

    page.scanning.selecting.start(idAt(page));
    page.scanning.selecting.use();
    await settled();

    expect(page.scaler.parts.at(-1)).toEqual({ quarters: 1, region: WHOLE });
    expect(page.sent).toHaveLength(2);
  });

  test("SCAN-052 a photo that the app turns while the reader selects keeps the frame, and the region replaces both", async () => {
    const first = later<ScanAnswer>();
    const turned = later<ScanAnswer>();
    const page = madeScanning(keptDevice());
    await settled();
    page.answers.push(first.answer, turned.answer);
    page.scanning.add(PHOTO);
    await settled();
    const firstId = idAt(page);
    page.scanning.selecting.start(firstId);
    page.scanning.selecting.moveCorner("bottomRight", 0.5, 1);

    first.give(SIDEWAYS);
    await settled();
    expect(idAt(page)).not.toBe(firstId);
    expect(page.scanning.selecting.selected.value?.region).toEqual(HALF);
    turned.give(UPRIGHT);
    await settled();
    const turnedId = idAt(page);
    page.scanning.selecting.use();
    await settled();

    expect(page.scanning.photos.value).toHaveLength(1);
    expect(page.removed).toEqual([firstId, turnedId]);
    expect(page.scaler.parts.at(-1)).toEqual({ quarters: 0, region: HALF });
  });

  test("DEVICE-025 a second selection is cut from the whole photo", async () => {
    // A region comes out with another size than the whole photo, so that the two are told apart.
    const given: number[] = [];
    const scaler: PhotoScaler = {
      scale: async (image, part) => {
        given.push(image.size);
        return Promise.resolve({ bytes: new Uint8Array(part === undefined ? 7 : 2), mediaType: "image/jpeg" });
      },
    };
    const page = await withPhoto(UPRIGHT, { scaler });
    await useLeftHalf(page);
    page.scanning.selecting.start(idAt(page));
    page.scanning.selecting.moveCorner("topLeft", 0.2, 0);

    page.scanning.selecting.use();
    await settled();

    // The first selection and the second one both cut the photo of seven bytes, and never the region of two.
    expect(given.slice(1)).toEqual([7, 7]);
    expect(page.scanning.photos.value).toHaveLength(1);
  });

  test("SCAN-052 a photo that goes ends the selection", async () => {
    const page = await withPhoto();
    page.scanning.selecting.start(idAt(page));

    page.scanning.remove(idAt(page));

    expect(page.scanning.selecting.selected.value).toBeNull();
  });
});
