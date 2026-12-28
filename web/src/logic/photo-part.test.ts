import { describe, expect, test } from "vitest";

import { isSamePart, isWholeRegion, movedCorner, SMALLEST_SIDE, turnedRegion, WHOLE, type Corner } from "./photo-part";
import type { Region } from "./ports";

const MIDDLE: Region = { left: 0.2, top: 0.3, width: 0.5, height: 0.4 };

describe("a region of a photo", () => {
  test("SCAN-051 a corner moves with its two sides, and the other sides stay", () => {
    expect(movedCorner(MIDDLE, "topLeft", 0.1, 0.1)).toEqual({ left: 0.1, top: 0.1, width: 0.6, height: 0.6 });
    expect(movedCorner(MIDDLE, "bottomRight", 0.9, 0.8)).toEqual({ left: 0.2, top: 0.3, width: 0.7, height: 0.5 });
    expect(movedCorner(MIDDLE, "topRight", 0.9, 0.1)).toEqual({ left: 0.2, top: 0.1, width: 0.7, height: 0.6 });
    expect(movedCorner(MIDDLE, "bottomLeft", 0.1, 0.9)).toEqual({ left: 0.1, top: 0.3, width: 0.6, height: 0.6 });
  });

  test.each<[Corner]>([["topLeft"], ["topRight"], ["bottomLeft"], ["bottomRight"]])(
    "SCAN-051 the %s corner stays within the photo",
    (corner) => {
      const isLeft = corner.endsWith("Left");
      const isTop = corner.startsWith("top");

      const moved = movedCorner(MIDDLE, corner, isLeft ? -1 : 2, isTop ? -1 : 2);

      expect(isLeft ? moved.left : moved.left + moved.width).toBeCloseTo(isLeft ? 0 : 1);
      expect(isTop ? moved.top : moved.top + moved.height).toBeCloseTo(isTop ? 0 : 1);
    },
  );

  test.each<[Corner]>([["topLeft"], ["topRight"], ["bottomLeft"], ["bottomRight"]])(
    "SCAN-051 the %s corner stops at the smallest side from the opposite one",
    (corner) => {
      const isLeft = corner.endsWith("Left");
      const isTop = corner.startsWith("top");

      const moved = movedCorner(MIDDLE, corner, isLeft ? 1 : 0, isTop ? 1 : 0);

      expect(moved.width).toBeCloseTo(SMALLEST_SIDE);
      expect(moved.height).toBeCloseTo(SMALLEST_SIDE);
    },
  );

  test("SCAN-051 a quarter turns the region with its photo, and four give it back", () => {
    expect(turnedRegion(MIDDLE, 1)).toEqual({ left: 0.3, top: 0.2, width: 0.4, height: 0.5 });
    expect(turnedRegion(MIDDLE, 0)).toEqual(MIDDLE);
    expect(turnedRegion(turnedRegion(turnedRegion(turnedRegion(MIDDLE, 1), 1), 1), 1)).toEqual(MIDDLE);
    expect(turnedRegion(MIDDLE, 2)).toEqual(turnedRegion(turnedRegion(MIDDLE, 1), 1));
  });

  test("SCAN-054 only the whole photo is the whole region, and two parts are the same or not", () => {
    expect(isWholeRegion(WHOLE)).toBe(true);
    expect(isWholeRegion(MIDDLE)).toBe(false);
    expect(isSamePart({ quarters: 1, region: MIDDLE }, { quarters: 1, region: { ...MIDDLE } })).toBe(true);
    expect(isSamePart({ quarters: 1, region: MIDDLE }, { quarters: 2, region: MIDDLE })).toBe(false);
    expect(isSamePart({ quarters: 0, region: WHOLE }, { quarters: 0, region: MIDDLE })).toBe(false);
  });
});
