import { expect, test } from "vitest";

import { canHandIn, roomFor, SUMMARY_MAX_LENGTH } from "./summary-room";

const letters = (count: number): string => "a".repeat(count);

test.each([
  ["nothing", "", false, null],
  ["spaces only", "  \n ", false, null],
  ["a short text", "A fox.", true, null],
  ["one character before the limit is near", letters(3_499), true, null],
  ["500 characters left", letters(3_500), true, { kind: "left", count: 500 }],
  ["the longest text", letters(4_000), true, { kind: "left", count: 0 }],
  ["one character too many", letters(4_001), false, { kind: "tooMany", count: 1 }],
  ["spaces around the longest text", ` ${letters(4_000)}\n`, true, { kind: "left", count: 0 }],
  // An emoji is one character to the core server and to a reader, and two code units to the browser.
  ["emoji", "🦊".repeat(4_000), true, { kind: "left", count: 0 }],
])("SCREEN-026 the room for %s", (_name, text, allowed, room) => {
  expect(canHandIn(text)).toBe(allowed);
  expect(roomFor(text)).toEqual(room);
});

test("SCREEN-026 the limit is that of the core server", () => {
  expect(SUMMARY_MAX_LENGTH).toBe(4_000);
});

test.each([
  ["nothing", "", true],
  ["spaces only", "  \n ", true],
  ["a short text", "A fox.", true],
  ["one character too many", letters(4_001), false],
])("SCREEN-031 a reader who may leave the summary out hands in %s", (_name, text, allowed) => {
  expect(canHandIn(text, true)).toBe(allowed);
});
