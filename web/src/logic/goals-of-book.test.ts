import { expect, test } from "vitest";

import { knownLanguage } from "../mock/language";
import { averagesOfBook, countsOfBook } from "./goals-of-book";
import type { ReadingSessionStatistics } from "./ports";

const fox = "00000000-0000-4000-9000-000000000001";
const owl = "00000000-0000-4000-9000-000000000002";

function session(statistics: Readonly<Record<string, number>>, over: Partial<ReadingSessionStatistics> = {}): ReadingSessionStatistics {
  return {
    bookId: fox,
    day: "2026-03-10",
    language: knownLanguage("en"),
    startsBook: false,
    statistics: Object.entries(statistics).map(([key, value]) => ({ key, value })),
    ...over,
  };
}

/** One reading session for each speed, the first of them starting the book. */
function read(...speeds: number[]): ReadingSessionStatistics[] {
  return speeds.map((speed, nth) => session({ reading_speed: speed, understanding: 90 }, { startsBook: nth === 0 }));
}

const times = (count: number, value: number): number[] => Array.from({ length: count }, () => value);

function averages(sessions: readonly ReadingSessionStatistics[], goals: readonly string[] = ["reading_speed"]) {
  return averagesOfBook({ sessions, bookId: fox, goals, locale: "en" });
}

const messagesOf = (sessions: readonly ReadingSessionStatistics[], goals?: readonly string[]): string[] =>
  averages(sessions, goals).lines.map(({ message }) => message);

test("STAT-011 four reading sessions that count tell nothing, and five their average", () => {
  expect(averages(read(...times(4, 100)))).toEqual({ lines: [], tooFew: true });

  expect(averages(read(110, 110, 110, 115, 115))).toEqual({
    lines: [
      { skill: "reading_speed", message: "bookSpeed", values: { value: "112" } },
      { skill: "reading_speed", message: "bookUnderstanding", values: { value: "90%" } },
    ],
    tooFew: false,
  });
});

test("STAT-011 nineteen reading sessions tell their average, and twenty a change with both averages", () => {
  expect(averages(read(...times(9, 100), ...times(10, 130))).lines[0]).toMatchObject({ message: "bookSpeed" });

  expect(averages(read(...times(10, 98), ...times(10, 121))).lines[0]).toEqual({
    skill: "reading_speed",
    message: "bookSpeedUp",
    values: { first: "98", last: "121" },
  });
  expect(averages(read(...times(10, 121), ...times(10, 98))).lines[0]).toEqual({
    skill: "reading_speed",
    message: "bookSpeedDown",
    values: { first: "121", last: "98" },
  });
});

test("STAT-011 a difference within the noise tells one average", () => {
  const noisy = Array.from({ length: 20 }, (_, nth) => (nth < 10 || nth % 2 === 0 ? 100 : 160));

  expect(averages(read(...noisy)).lines[0]).toEqual({
    skill: "reading_speed",
    message: "bookSpeed",
    values: { value: "115" },
  });
});

test("STAT-011 only the reading sessions since the last start of the book count, and none of another book", () => {
  const sessions = [
    ...read(...times(6, 300)),
    session({ reading_speed: 500 }, { bookId: owl, startsBook: true }),
    ...read(...times(5, 100)),
    ...times(3, 0).map(() => session({ reading_speed: 900 }, { bookId: owl })),
  ];

  expect(averages(sessions).lines[0]?.values).toEqual({ value: "100" });
});

test("STAT-011 a reading session that does not count for a line is left out of it", () => {
  const sessions = [...read(...times(5, 100)), session({ understanding: 30 }), session({})];

  expect(averages(sessions).lines.map(({ values }) => values)).toEqual([{ value: "100" }, { value: "80%" }]);
});

test("STAT-011 without a start of the book in the answer there is nothing to tell", () => {
  const older = read(...times(8, 100)).map((each) => ({ ...each, startsBook: false }));

  expect(averages(older)).toEqual({ lines: [], tooFew: false });
});

test("SCREEN-089 without a goal there is nothing, and a goal of a later core server is left out", () => {
  expect(averages(read(...times(5, 100)), [])).toEqual({ lines: [], tooFew: false });
  expect(averages(read(...times(5, 100)), ["spelling"])).toEqual({ lines: [], tooFew: false });
});

test("SCREEN-089 the goals keep the order of the skills, and a reading speed comes with the understanding", () => {
  const sessions = read(...times(5, 100)).map((each) => ({
    ...each,
    statistics: [...each.statistics, { key: "right_inferential_answers", value: 50 }],
  }));

  expect(messagesOf(sessions, ["vocabulary", "reading_speed", "comprehension"])).toEqual([
    "bookInferential",
    "bookSpeed",
    "bookUnderstanding",
  ]);
});

test("SCREEN-089 several goals with too few reading sessions are told of once", () => {
  expect(averages(read(100, 100), ["comprehension", "reading_speed"])).toEqual({ lines: [], tooFew: true });
});

test("SCREEN-089 the vocabulary is told of while no word of the book is learned, to a reader with that goal", () => {
  const sentence = { skill: "vocabulary", message: "celebrationWords", values: {} };

  expect(countsOfBook({ statistics: [], goals: ["vocabulary"] })).toEqual([sentence]);
  expect(countsOfBook({ statistics: [{ key: "words_learned", value: 2 }], goals: ["vocabulary"] })).toEqual([]);
  expect(countsOfBook({ statistics: [], goals: ["comprehension"] })).toEqual([]);
});
