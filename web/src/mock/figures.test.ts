// The figures of a book as the stand-ins derive them, with the rounding of the core server (STAT-016, STAT-017).
import { expect, test } from "vitest";

import { figuresOf, usualFiguresOf, type ForFigures } from "./figures";

const nothing: ForFigures = { understanding: null, speed: null, unknownWords: null, words: 0 };

function times(count: number, told: Partial<ForFigures>): ForFigures[] {
  return Array.from({ length: count }, () => ({ ...nothing, ...told }));
}

test.each([
  ["understanding", { understanding: 80 }, { key: "understanding", value: 80 }],
  ["the reading speed", { speed: 120 }, { key: "reading_speed", value: 120 }],
  ["the unknown words", { unknownWords: 1, words: 500 }, { key: "unknown_words_rate", value: 20 }],
] as const)("STAT-016 %s needs three reading sessions that have it", (_name, told, figure) => {
  expect(figuresOf(times(2, told))).toEqual([]);
  expect(figuresOf(times(3, told))).toEqual([figure]);
});

test("STAT-016 the understanding is the mean and the reading speed the median, rounded half up", () => {
  const sessions = [67, 67, 100].map((understanding) => ({ ...nothing, understanding }));
  expect(figuresOf(sessions)).toEqual([{ key: "understanding", value: 78 }]);

  const speeds = [100, 130, 101, 90].map((speed) => ({ ...nothing, speed }));
  expect(figuresOf(speeds)).toEqual([{ key: "reading_speed", value: 101 }]);
});

test("STAT-016 the rate is of all words together, in tenths", () => {
  const one = [{ ...nothing, unknownWords: 1, words: 400 }, ...times(2, { unknownWords: 1, words: 400 })];
  expect(figuresOf(one)).toEqual([{ key: "unknown_words_rate", value: 25 }]);

  const uneven = [{ ...nothing, unknownWords: 1, words: 100 }, ...times(2, { unknownWords: 1, words: 2000 })];
  expect(figuresOf(uneven)).toEqual([{ key: "unknown_words_rate", value: 7 }]);
});

test("STAT-016 none named counts as 0, and no search or no word counts neither way", () => {
  const sessions = [
    ...times(3, { unknownWords: 0, words: 100 }),
    { ...nothing, words: 1000 },
    { ...nothing, unknownWords: 4 },
  ];
  expect(figuresOf(sessions)).toEqual([{ key: "unknown_words_rate", value: 0 }]);
});

test("STAT-017 the usual figures take the last ten that have the figure, chosen for each figure apart", () => {
  const sessions = [
    { ...nothing, understanding: 0, speed: 500 },
    ...times(10, { understanding: 100 }),
    // Newer, without an understanding: they take no place in it.
    ...times(2, { speed: 100 }),
  ];

  expect(usualFiguresOf(sessions)).toEqual([
    { key: "understanding", value: 100 },
    { key: "reading_speed", value: 100 },
  ]);
  expect(usualFiguresOf(times(2, { speed: 100 }))).toEqual([]);
});
