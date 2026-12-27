import { expect, test } from "vitest";

import { scoreOf } from "./score";

test("SCREEN-058 a score is one sentence and each part as a number with its name", () => {
  const earned = {
    points: 64,
    parts: [
      { key: "reading", points: 40 },
      { key: "summary", points: 15 },
      { key: "inferential_questions", points: 5 },
      { key: "right_answers", points: 4 },
    ],
  };

  expect(scoreOf(earned, "en")).toEqual({
    line: { message: "scoreMany", values: { count: "64" } },
    parts: [
      { key: "reading", value: "40", name: "scorePartReading" },
      { key: "summary", value: "15", name: "scorePartSummary" },
      { key: "inferential_questions", value: "5", name: "scorePartInferential" },
      { key: "right_answers", value: "4", name: "scorePartRightAnswers" },
    ],
    note: null,
  });
});

test("SCREEN-058 the part of a day in a streak has its own name", () => {
  const earned = { points: 25, parts: [{ key: "reading", points: 20 }, { key: "streak", points: 5 }] };

  expect(scoreOf(earned, "en")?.parts[1]).toEqual({ key: "streak", value: "5", name: "scorePartStreak" });
});

test("SCREEN-058 the limit of the day is told only where it cut a part", () => {
  const cut = { points: 20, parts: [{ key: "reading", points: 20, limited: true }] };

  expect(scoreOf(cut, "en")?.note).toBe("scoreLimited");
  expect(scoreOf({ points: 20, parts: [{ key: "reading", points: 20 }] }, "en")?.note).toBeNull();
});

test("SCREEN-058 a part that the app does not know is something extra", () => {
  const later = { points: 7, parts: [{ key: "challenge", points: 3 }, { key: "constructor", points: 4 }] };

  expect(scoreOf(later, "en")?.parts.map(({ name }) => name)).toEqual(["scorePartExtra", "scorePartExtra"]);
});

test.each([
  [1, "scoreOne"],
  [2, "scoreMany"],
  [0, "scoreNone"],
] as const)("SCREEN-058 %i points are told as %s", (points, message) => {
  expect(scoreOf({ points, parts: [{ key: "reading", points }] }, "en")?.line.message).toBe(message);
});

test("SCREEN-059 without a score there is none, and one that is still to come waits without a word", () => {
  expect(scoreOf(undefined, "en")).toBeNull();
  expect(scoreOf({ points: 0, parts: [] }, "en")).toBeNull();
});
