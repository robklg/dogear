import { expect, test } from "vitest";

import { knownLanguage } from "../mock/language";
import { frontOf, graphs, lineOf, marksOf, othersOf } from "./graphs";
import type { ReadingSessionStatistics, Statistic } from "./ports";
import { yearUpTo } from "./year";

// From Monday 17 March 2025 to Sunday 15 March 2026.
const year = yearUpTo("2026-03-14");

function dayFrom(day: string, days: number): string {
  const date = new Date(`${day}T00:00:00.000Z`);
  date.setUTCDate(date.getUTCDate() + days);
  return date.toISOString().slice(0, 10);
}

function session(day: string, statistics: Readonly<Record<string, number>> = {}, startsBook = false): ReadingSessionStatistics {
  const list: Statistic[] = Object.entries(statistics).map(([key, value]) => ({ key, value }));
  return {
    bookId: "00000000-0000-4000-8000-00000000000b",
    day,
    language: knownLanguage("en"),
    startsBook,
    statistics: list,
  };
}

/** Reading sessions on days that follow each other, the last on 10 March 2026. */
function speeds(...values: number[]): ReadingSessionStatistics[] {
  return values.map((value, nth) =>
    session(dayFrom("2026-03-10", nth - values.length + 1), { reading_speed: value, understanding: 100 }),
  );
}

const [comprehension, speed] = graphs;
const speedPanel = speed?.panels[0];
const understandingPanel = speed?.panels[1];
const inferentialPanel = comprehension?.panels[0];

function line(sessions: readonly ReadingSessionStatistics[], count = 30, panel = speedPanel) {
  if (panel === undefined) {
    throw new Error("There is no such panel.");
  }
  return lineOf({ panel, sessions, year, count, locale: "en" });
}

test("SCREEN-064 the graphs of the goals stand in front, in the order of the skills", () => {
  const skills = (found: typeof graphs) => found.map(({ skill }) => skill);

  expect(graphs.map(({ skill }) => skill)).toEqual(["comprehension", "reading_speed", "vocabulary"]);
  expect(skills(frontOf(["reading_speed"]))).toEqual(["reading_speed"]);
  expect(skills(othersOf(["reading_speed"]))).toEqual(["vocabulary", "comprehension"]);
  expect(skills(frontOf(["comprehension"]))).toEqual(["comprehension"]);
  expect(skills(othersOf(["comprehension"]))).toEqual(["vocabulary", "reading_speed"]);
  expect(skills(frontOf(["reading_speed", "comprehension"]))).toEqual(["comprehension", "reading_speed"]);
  expect(skills(othersOf(["reading_speed", "comprehension"]))).toEqual(["vocabulary"]);
  expect(skills(frontOf([]))).toEqual([]);
  expect(skills(frontOf(["vocabulary"]))).toEqual(["vocabulary"]);
  expect(skills(othersOf(["vocabulary"]))).toEqual(["comprehension", "reading_speed"]);
});

test("SCREEN-066 the understanding is the second panel of the reading speed", () => {
  expect(speed?.panels.map(({ key }) => key)).toEqual(["reading_speed", "understanding"]);
  expect(comprehension?.panels.map(({ key }) => key)).toEqual(["right_inferential_answers"]);
});

test("STAT-006 a line starts at five reading sessions of the year", () => {
  const few = line(speeds(100, 100, 100, 100));

  expect(few.plot).toBeNull();
  expect(few.newest).toBeNull();
  expect(few.change).toEqual({ message: "graphTooFew", values: { needed: "5", count: "4" } });
  expect(line(speeds(100, 100, 100, 100, 110)).plot?.points).toHaveLength(1);
  expect(line(speeds(100, 100, 100, 100, 110)).newest).toEqual({
    key: "reading_speed",
    value: "102",
    name: "statisticReadingSpeed",
  });
});

test("STAT-006 another number of the average gives other points", () => {
  const sessions = speeds(...Array.from({ length: 10 }, () => 100), ...Array.from({ length: 10 }, () => 200));

  expect(line(sessions, 10).newest?.value).toBe("200");
  expect(line(sessions, 20).newest?.value).toBe("150");
});

test("STAT-006 two reading sessions of one day give one point, the last average of the day", () => {
  const sessions = [...speeds(100, 100, 100, 100, 100), session("2026-03-10", { reading_speed: 220 })];

  const { plot, newest } = line(sessions);

  expect(plot?.points).toHaveLength(1);
  expect(newest?.value).toBe("120");
});

test("STAT-006 reading sessions from before the year fill the first point of the year", () => {
  const before = [1, 2, 3, 4, 5].map((day) => session(`2025-03-0${String(day)}`, { reading_speed: 200 }));
  const inYear = speeds(100, 100, 100, 100, 100);

  const { plot } = line([...before, ...inYear]);

  expect(plot?.points).toHaveLength(5);
  // Six values: five of 200 and one of 100, on a scale to 200.
  expect(plot?.top).toBe("200");
  expect(plot?.points[0]?.y).toBeCloseTo(1 - (1100 / 6) / 200);
});

test("STAT-006 four reading sessions of the year are too few, however many are older", () => {
  const before = Array.from({ length: 40 }, () => session("2025-03-01", { reading_speed: 100 }));

  const { plot, change } = line([...before, ...speeds(100, 100, 100, 100)]);

  expect(plot).toBeNull();
  expect(change).toEqual({ message: "graphTooFew", values: { needed: "5", count: "4" } });
});

test("STAT-007 values before the year change no sentence", () => {
  const inYear = speeds(...Array.from({ length: 20 }, () => 100));
  for (const value of [10, 500]) {
    const before = Array.from({ length: 30 }, () => session("2025-03-01", { reading_speed: value }));

    expect(line([...before, ...inYear]).change).toEqual({ message: "changeNone", values: {} });
  }
});

test("SCREEN-068 each panel says its own sentence", () => {
  const up = speeds(...Array.from({ length: 10 }, () => 100), ...Array.from({ length: 10 }, () => 200));
  const down = [...up].reverse().map((each, nth) => ({ ...each, day: up[nth]?.day ?? each.day }));

  expect(line(up).change.message).toBe("changeSpeedUp");
  expect(line(down).change.message).toBe("changeSpeedDown");
  expect(line(up, 30, understandingPanel).change.message).toBe("changeNone");
  expect(line(speeds(100, 100, 100, 100, 100)).change).toEqual({
    message: "changeTooFew",
    values: { needed: "20", count: "5" },
  });
  const understood = (first: number, last: number) =>
    Array.from({ length: 20 }, (_, nth) =>
      session(dayFrom("2026-02-10", nth), { understanding: nth < 10 ? first : last }),
    );
  expect(line(understood(60, 100), 30, understandingPanel).change.message).toBe("changeUnderstandingUp");
  expect(line(understood(100, 60), 30, understandingPanel).change.message).toBe("changeDown");
  const inferred = Array.from({ length: 20 }, (_, nth) =>
    session(dayFrom("2026-02-10", nth), { right_inferential_answers: nth < 10 ? 50 : 100 }),
  );
  expect(line(inferred, 30, inferentialPanel).change.message).toBe("changeInferentialUp");
});

test("SCREEN-066 a reading session without a reading speed changes the understanding and not the speed", () => {
  const sessions = speeds(100, 100, 100, 100, 100);
  const low = session("2026-03-11", { understanding: 0 });

  expect(line([...sessions, low]).newest?.value).toBe("100");
  expect(line([...sessions, low], 30, understandingPanel).newest?.value).toBe("83%");
});

test("the scale of a reading speed ends at a multiple of 50, and that of a share at 100", () => {
  expect(line(speeds(101, 101, 101, 101, 101)).plot?.top).toBe("150");
  expect(line(speeds(100, 100, 100, 100, 100), 30, understandingPanel).plot?.top).toBe("100%");
});

test("SCREEN-070 a line is named with what it shows, its days and its values at both ends", () => {
  const sessions = speeds(100, 100, 100, 100, 100, 160);

  expect(line(sessions).plot?.name).toEqual({
    message: "lineName",
    values: { name: "Reading speed", from: "March 9, 2026", to: "March 10, 2026", first: "100", last: "110" },
  });
});

test("SCREEN-067 each start of a book within the year has a mark with a number", () => {
  const sessions = [
    session("2025-03-01", {}, true),
    session("2025-06-01", {}, true),
    session("2025-06-02"),
    session("2025-12-01", {}, true),
  ];

  const marks = marksOf(sessions, year);

  expect(marks.map(({ number, showsNumber, day }) => [number, showsNumber, day])).toEqual([
    [1, true, "2025-06-01"],
    [2, true, "2025-12-01"],
  ]);
});

test("SCREEN-067 a number that lies too close or too near the right edge is left out, and the mark stays", () => {
  const starts = ["2025-06-01", "2025-06-10", "2025-12-01", "2026-03-15"].map((day) => session(day, {}, true));

  expect(marksOf(starts, year).map(({ showsNumber }) => showsNumber)).toEqual([true, false, true, false]);
});
