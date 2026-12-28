import { describe, expect, test } from "vitest";

import { takeFaults } from "./faults";
import type { StoredPhoto } from "./ports";
import { parseStoredPhotos } from "./stored-photos";

const PHOTO: StoredPhoto = {
  kind: "photo",
  id: "photo-1",
  sessionId: "session-1",
  accountId: "account-1",
  takenAt: "2026-03-14T16:21:00.000Z",
  photo: { bytes: new Uint8Array([1, 2]), mediaType: "image/jpeg" },
  outcome: { kind: "read", pages: [{ number: 12, words: 200 }, { words: 5 }] },
};
const WHOLE = { left: 0, top: 0, width: 1, height: 1 };
const REMOVAL: StoredPhoto = { kind: "removal", id: "photo-2", sessionId: "session-1", accountId: "account-1" };

describe("what the device stored of photos", () => {
  test("DEVICE-005 photos and removals are read back, whatever became of them", () => {
    const stored = [
      PHOTO,
      REMOVAL,
      { ...PHOTO, id: "photo-3", outcome: { kind: "notSent" } },
      { ...PHOTO, id: "photo-4", outcome: { kind: "refused", code: "page_not_recognised" } },
      { ...PHOTO, id: "photo-5", retakeOf: "photo-1", isFine: true },
    ];

    expect(parseStoredPhotos(stored)).toEqual(stored);
    expect(takeFaults()).toEqual([]);
  });

  test("DEVICE-026 that a photo was asked for is read back", () => {
    const stored = [{ ...PHOTO, asked: true }, { ...PHOTO, id: "photo-3", asked: false }, { ...PHOTO, id: "photo-4" }];

    expect(parseStoredPhotos(stored)).toEqual(stored);
    expect(takeFaults()).toEqual([]);
  });

  test("DEVICE-026 FAULT-001 a mark of another type is told and left out", () => {
    expect(parseStoredPhotos([{ ...PHOTO, asked: "yes" }])).toEqual([]);
    expect(takeFaults()).toEqual([{ kind: "unreadableStoredValue", value: "pagePhoto" }]);
  });

  test("DEVICE-025 a region and a turned photo are read back with the photo that they were made from", () => {
    const whole = { bytes: new Uint8Array([3]), mediaType: "image/jpeg" as const };
    const part = { whole, quarters: 1 as const, region: { left: 0.1, top: 0, width: 0.5, height: 1 } };
    const stored = [
      { ...PHOTO, part, replaces: "photo-0", turning: "reader" as const },
      { ...PHOTO, id: "photo-3", turning: "app" as const },
      { ...PHOTO, id: "photo-4", turning: "tried" as const },
      {
        ...PHOTO,
        id: "photo-5",
        outcome: { kind: "read" as const, pages: [{ number: 12, words: 200, orientation: "left" as const }] },
      },
    ];

    expect(parseStoredPhotos(stored)).toEqual(stored);
    expect(takeFaults()).toEqual([]);
  });

  test.each([
    ["a whole photo that is none", { part: { whole: { bytes: 1 }, quarters: 0, region: WHOLE } }],
    ["quarters beyond three", { part: { whole: PHOTO.photo, quarters: 4, region: WHOLE } }],
    ["a region that lacks a side", { part: { whole: PHOTO.photo, quarters: 0, region: { left: 0, top: 0, width: 1 } } }],
    ["a region that is no object", { part: { whole: PHOTO.photo, quarters: 0, region: "all" } }],
    ["a part that is no object", { part: "all" }],
    ["a replaced photo that is no identifier", { replaces: 1 }],
    ["an unknown way of turning", { turning: "nobody" }],
    ["an unknown orientation", { outcome: { kind: "read", pages: [{ words: 5, orientation: "crooked" }] } }],
  ])("DEVICE-025 FAULT-001 %s is told and left out", (_name, broken) => {
    expect(parseStoredPhotos([{ ...PHOTO, ...broken }])).toEqual([]);
    expect(takeFaults()).toEqual([{ kind: "unreadableStoredValue", value: "pagePhoto" }]);
  });

  test("FAULT-001 a record that cannot be read is told and left out", () => {
    const unreadable = [
      null,
      { ...PHOTO, kind: "other" },
      { ...PHOTO, id: 1 },
      { ...PHOTO, retakeOf: 1 },
      { ...PHOTO, isFine: "yes" },
      { ...PHOTO, photo: { bytes: "page", mediaType: "image/jpeg" } },
      { ...PHOTO, outcome: { kind: "read", pages: [{ words: "5" }] } },
      { ...PHOTO, outcome: { kind: "refused", code: "a_code_of_a_later_version" } },
    ];

    expect(parseStoredPhotos([...unreadable, REMOVAL])).toEqual([REMOVAL]);
    expect(takeFaults()).toEqual([{ kind: "unreadableStoredValue", value: "pagePhoto" }]);
  });
});
