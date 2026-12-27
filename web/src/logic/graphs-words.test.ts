import { expect, test } from "vitest";

import { knownLanguage } from "../mock/language";
import { countLineOf, graphs } from "./graphs";
import type { ReadingSessionStatistics } from "./ports";
import { shownOverTime } from "./statistics-over-time";
import { placeOf, yearUpTo } from "./year";

const today = "2026-03-14";
// From Monday 17 March 2025 to Sunday 15 March 2026.
const year = yearUpTo(today);

function session(day: string, learned = 0, language = "en"): ReadingSessionStatistics {
  return {
    bookId: "00000000-0000-4000-8000-00000000000b",
    day,
    language: knownLanguage(language),
    startsBook: false,
    statistics: [
      { key: "reading_minutes", value: 20 },
      ...(learned === 0 ? [] : [{ key: "words_learned", value: learned }]),
    ],
  };
}

const panel = graphs.find(({ skill }) => skill === "vocabulary")?.panels[0];

function line(sessions: readonly ReadingSessionStatistics[]) {
  if (panel?.draws !== "count") {
    throw new Error("There is no panel of words.");
  }
  return countLineOf({ panel, sessions, year, today, locale: "en" });
}

function points(sessions: readonly ReadingSessionStatistics[]): readonly (readonly [number, number])[] {
  return (line(sessions).plot?.points ?? []).map(({ x, y }) => [x, Math.round((1 - y) * 100) / 100] as const);
}

const at = (day: string): number => placeOf(day, year) ?? -1;

test("STAT-010 the line starts at the words learned before the year and runs to today", () => {
  const sessions = [session("2025-01-01", 3), session("2025-06-01", 4), session("2026-01-01", 12)];

  expect(points(sessions)).toEqual([
    [0, 0.15],
    [at("2025-06-01"), 0.2],
    [at("2026-01-01"), 0.6],
    [at(today), 0.6],
  ]);
  expect(line(sessions).plot?.top).toBe("20");
  expect(line(sessions).newest).toEqual({ key: "words_learned", value: "12", name: "statisticWordsLearned" });
  expect(line(sessions).change).toEqual({ message: "graphWordsYear", values: { count: "9" } });
});

test("STAT-010 without a word from before the year it starts at zero on the first reading session", () => {
  const sessions = [session("2025-09-01"), session("2025-10-01", 1)];

  expect(points(sessions)).toEqual([
    [at("2025-09-01"), 0],
    [at("2025-10-01"), 0.1],
    [at(today), 0.1],
  ]);
});

test("STAT-010 of two reading sessions on one day the count after the last is drawn", () => {
  const sessions = [session("2025-09-01"), session("2026-03-10", 1), session("2026-03-10", 3)];

  expect(points(sessions)).toEqual([
    [at("2025-09-01"), 0],
    [at("2026-03-10"), 0.3],
    [at(today), 0.3],
  ]);
});

test("SCREEN-075 one word has its own sentence", () => {
  const sessions = [session("2026-03-10", 1)];

  expect(line(sessions).newest?.name).toBe("statisticWordLearned");
  expect(line(sessions).change).toEqual({ message: "graphWordsYearOne", values: { count: "1" } });
});

test("SCREEN-075 without a learned word the line lies at zero and says so", () => {
  const sessions = [session("2026-03-10")];

  expect(line(sessions).change).toEqual({ message: "graphWordsNone", values: {} });
  expect(line(sessions).newest?.value).toBe("0");
  expect(points(sessions)).toEqual([
    [at("2026-03-10"), 0],
    [at(today), 0],
  ]);
  expect(line(sessions).plot?.name.values).toMatchObject({ name: "Words learned", first: "0", last: "0" });
});

const input = { today, days: [], language: null, locale: "en" as const, titleOf: (): null => null, count: 30 };

function words(goals: readonly string[], sessions: readonly ReadingSessionStatistics[], count = 30) {
  const shown = shownOverTime({ ...input, goals, sessions, count });
  return [...(shown?.front ?? []), ...(shown?.others ?? [])].find(({ skill }) => skill === "vocabulary");
}

test("SCREEN-075 the sentence of how a word is learned stands only while none was learned in the year", () => {
  expect(words(["vocabulary"], [session("2026-03-10")])?.hint).toEqual({ message: "graphWordsHint", values: {} });
  expect(words(["vocabulary"], [session("2026-03-10", 2)])?.hint).toBeNull();
});

test("SCREEN-064 without the goal the graph shows only once a word is learned", () => {
  expect(words([], [session("2026-03-10")])).toBeUndefined();
  expect(words([], [session("2026-03-10", 1)])).toBeDefined();
  expect(words(["vocabulary"], [session("2026-03-10")])).toBeDefined();
});

test("SCREEN-064 with the goal the graph of words stands in front", () => {
  const shown = shownOverTime({ ...input, goals: ["vocabulary"], sessions: [session("2026-03-10", 1)] });

  expect(shown?.front.map(({ skill }) => skill)).toContain("vocabulary");
});

test("STAT-010 the chosen average changes nothing", () => {
  const sessions = [session("2026-03-01", 1), session("2026-03-10", 2)];

  expect(words(["vocabulary"], sessions, 10)).toEqual(words(["vocabulary"], sessions, 50));
});

test("STAT-010 each book language has its own count", () => {
  const sessions = [session("2026-03-01", 4, "en"), session("2026-03-10", 1, "nl")];

  expect(words(["vocabulary"], sessions)?.lines[0]?.newest?.value).toBe("1");
});
