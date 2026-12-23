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
