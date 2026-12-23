import { expect, test } from "vitest";

import { formatElapsed, momentInWords, readingTimeInWords, startOfText } from "./format";

const second = 1_000;
const minute = 60 * second;
const hour = 60 * minute;

test.each([
  ["en", /^Saturday, March 14 at 4:05\sPM$/],
  ["nl", /^zaterdag 14 maart om 16:05$/],
])("a moment reads in %s by the clock of the device", (locale, words) => {
  // Without a time zone the moment is one of the device, wherever the test runs.
  expect(momentInWords("2026-03-14T16:05:00", locale)).toMatch(words);
});

test.each([
  ["a text of 120 characters whole", "a".repeat(120), "a".repeat(120)],
  ["a longer one with an ellipsis", "a".repeat(121), `${"a".repeat(120)}…`],
  ["no space before the ellipsis", `${"a".repeat(119)} b`, `${"a".repeat(119)}…`],
  ["a blank one as nothing", "  \n", ""],
])("the start of a text shows %s", (_, text, start) => {
  expect(startOfText(text)).toBe(start);
});

test.each([
  [0, "0:00"],
  [999, "0:00"],
  [59 * second, "0:59"],
  [minute, "1:00"],
  [20 * minute + 5 * second, "20:05"],
  [hour, "1:00:00"],
  [hour + 2 * minute + 5 * second, "1:02:05"],
  [11 * hour, "11:00:00"],
])("%i milliseconds of reading time read as %s", (milliseconds, text) => {
  expect(formatElapsed(milliseconds)).toBe(text);
});

test.each([
  [0, "en", null],
  [minute - 1, "en", null],
  [minute, "en", "1 minute"],
  [23 * minute + 41 * second, "en", "23 minutes"],
  [59 * minute + 59 * second, "en", "59 minutes"],
  [hour, "en", "1 hour"],
  [hour + 5 * minute, "en", "1 hour and 5 minutes"],
  [2 * hour + minute, "en", "2 hours and 1 minute"],
  [2 * hour, "en", "2 hours"],
  [minute, "nl", "1 minuut"],
  [23 * minute + 41 * second, "nl", "23 minuten"],
  [hour + 5 * minute, "nl", "1 uur en 5 minuten"],
] as const)("%i milliseconds of reading time are told in %s as %s", (milliseconds, locale, words) => {
  expect(readingTimeInWords(milliseconds, locale)).toBe(words);
});
