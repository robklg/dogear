import { describe, expect, test } from "vitest";

import { isReadUpright, orientationOf, quartersToUpright, TURNING } from "./orientation";

describe("the orientation of a photo", () => {
  test("SCAN-055 the app turns by itself", () => {
    expect(TURNING).toBe("itself");
  });

  test("SCAN-055 is that of its pages with words, where they all have one", () => {
    expect(orientationOf([{ words: 5, orientation: "left" }, { words: 3, orientation: "left" }])).toBe("left");
    expect(orientationOf([{ words: 5, orientation: "right" }, { words: 0 }])).toBe("right");
  });

  test("SCAN-055 is upright where the pages differ, where none has one, and where only a page without text is turned", () => {
    expect(orientationOf([{ words: 5, orientation: "left" }, { words: 3 }])).toBeNull();
    expect(orientationOf([{ words: 5, orientation: "left" }, { words: 3, orientation: "right" }])).toBeNull();
    expect(orientationOf([{ words: 5 }, { words: 3 }])).toBeNull();
    expect(orientationOf([{ words: 5 }, { words: 0, orientation: "left" }])).toBeNull();
    expect(orientationOf([])).toBeNull();
  });

  test("SCAN-055 is read upright only where it has pages with words and each is upright", () => {
    const upright = { words: 9 };
    const turned = { words: 9, orientation: "left" as const };

    expect(isReadUpright([upright, { words: 0, orientation: "left" }])).toBe(true);
    expect(isReadUpright([upright, turned])).toBe(false);
    expect(isReadUpright([{ words: 0 }])).toBe(false);
  });

  test("SCAN-055 the quarters clockwise that make it upright", () => {
    expect([quartersToUpright("left"), quartersToUpright("bottom"), quartersToUpright("right")]).toEqual([1, 2, 3]);
  });
});
