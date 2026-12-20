import { expect, test } from "vitest";

import { formatElapsed } from "./format";

const second = 1_000;
const minute = 60 * second;
const hour = 60 * minute;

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
