import { expect, test } from "vitest";

import { knownLanguage } from "../mock/language";
import type { ReadingSessionStatistics } from "./ports";
import { weeksOf } from "./weeks";

function session(day: string, minutes: number, language = "en"): ReadingSessionStatistics {
  return {
    bookId: "00000000-0000-4000-8000-00000000000b",
    day,
    language: knownLanguage(language),
    startsBook: false,
    statistics: [{ key: "reading_minutes", value: minutes }],
  };
}

// 2026-03-14 is a Saturday, in the week from Monday 9 March.
const today = "2026-03-14";

/** The number of each week, by its place from the last one. */
const counts = (bars: { readonly heights: readonly number[] }, most: number): number[] =>
  bars.heights.map((height) => Math.round(height * most));

test("STAT-008 Sunday and Monday are in two weeks", () => {
  const { days } = weeksOf([session("2026-03-08", 5), session("2026-03-09", 5)], today, "en");

  expect(counts(days, 7).slice(-2)).toEqual([1, 1]);
});

test("STAT-008 two reading sessions on one day are one day read, and their minutes add up", () => {
  const { now, minutes } = weeksOf([session("2026-03-10", 20), session("2026-03-10", 50)], today, "en");

  expect(now.map(({ value }) => value)).toEqual(["1", "1 hr 10 min"]);
  expect(minutes.heights.at(-1)).toBeCloseTo(70 / 120);
  expect(minutes.top).toBe("2 hr");
});

test("STAT-008 a day with a reading session of zero minutes counts", () => {
  expect(weeksOf([session("2026-03-10", 0)], today, "en").now.map(({ value }) => value)).toEqual(["1", "0 min"]);
});

test("STAT-008 there are 52 weeks, a week without reading is zero and a day before them does not count", () => {
  const { minutes, days } = weeksOf([session("2025-03-16", 30), session("2025-03-17", 40)], today, "en");

  expect(days.heights).toHaveLength(52);
  expect(counts(days, 7)).toEqual([1, ...Array.from({ length: 51 }, () => 0)]);
  expect(minutes.top).toBe("1 hr");
});

test("STAT-008 the weeks go over a new year and a change of the clock", () => {
  const { days } = weeksOf(
    [session("2025-12-31", 5), session("2026-01-01", 5), session("2025-03-30", 5), session("2025-03-31", 5)],
    today,
    "en",
  );

  expect(counts(days, 7).filter((count) => count > 0)).toEqual([1, 1, 2]);
});

test("STAT-008 every language counts", () => {
  const { now } = weeksOf([session("2026-03-10", 5), session("2026-03-11", 5, "nl")], today, "en");

  expect(now.map(({ value, name }) => [value, name])).toEqual([
    ["2", "statisticDaysRead"],
    ["10 min", "statisticReadingTime"],
  ]);
});

test("SCREEN-065 one day read has its own name", () => {
  expect(weeksOf([session("2026-03-10", 5)], today, "en").now[0]?.name).toBe("statisticDayRead");
});

test("SCREEN-070 the bars are named with their first and last day, the most and this week", () => {
  const { days, minutes } = weeksOf(
    [session("2026-03-02", 20), session("2026-03-03", 20), session("2026-03-10", 5)],
    today,
    "en",
  );

  expect(days.name).toEqual({
    message: "barsName",
    values: { name: "Days read in each week", from: "March 17, 2025", to: "March 14, 2026", most: "2", now: "1" },
  });
  expect(minutes.name.values).toMatchObject({ name: "Reading time in each week", most: "40 min", now: "5 min" });
});
