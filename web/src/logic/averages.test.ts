import { expect, test } from "vitest";

import { averageChoices, changeOf, DEFAULT_AVERAGE, halvesOf, movingAverages } from "./averages";

const times = (count: number, value: number): number[] => Array.from({ length: count }, () => value);
/** Values in turn, `count` of each pair. */
const spread = (count: number, low: number, high: number): number[] =>
  Array.from({ length: count }, (_, nth) => (nth % 2 === 0 ? low : high));

test("STAT-006 a line has no point for four values and one for five", () => {
  expect(movingAverages([1, 2, 3, 4], 30)).toEqual([null, null, null, null]);
  expect(movingAverages([1, 2, 3, 4, 5], 30)).toEqual([null, null, null, null, 3]);
});

test("STAT-006 with 10 the eleventh value leaves the first out", () => {
  const values = [110, ...times(9, 10), 10];

  const averages = movingAverages(values, 10);

  expect(averages.at(-2)).toBe(20);
  expect(averages.at(-1)).toBe(10);
});

test("STAT-006 while there are fewer values than the number, the average takes all of them", () => {
  expect(movingAverages([2, 4, 6, 8, 10, 12], 50).slice(4)).toEqual([6, 7]);
});

test("STAT-006 the choices are 10, 20, 30 and 50, and 30 without one", () => {
  expect(averageChoices).toEqual([10, 20, 30, 50]);
  expect(DEFAULT_AVERAGE).toBe(30);
});

test("STAT-007 nineteen values need twenty, and twenty can name a change", () => {
  expect(changeOf([...times(9, 100), ...times(10, 200)], 30)).toEqual({ needed: 20 });
  expect(changeOf([...times(10, 100), ...times(10, 200)], 30)).toBe("up");
});

test("STAT-007 a clear rise is up and a clear fall is down", () => {
  expect(changeOf([...spread(10, 95, 105), ...spread(10, 135, 145)], 30)).toBe("up");
  expect(changeOf([...spread(10, 135, 145), ...spread(10, 95, 105)], 30)).toBe("down");
});

test("STAT-007 a difference of three standard errors is none, and one just above is named", () => {
  // Ten values of 100, then five of 100 and five of 160: a difference of 30, and a standard error of 10.
  expect(changeOf([...times(10, 100), ...spread(10, 100, 160)], 30)).toBe("none");
  expect(changeOf([...times(10, 100), ...spread(10, 101, 161)], 30)).toBe("up");
});

test("STAT-007 a difference under five is none, and one of five is named", () => {
  expect(changeOf([...times(10, 100), ...times(10, 104.9)], 30)).toBe("none");
  expect(changeOf([...times(10, 100), ...times(10, 105)], 30)).toBe("up");
});

test("STAT-007 one outlier in a flat row is no change", () => {
  expect(changeOf([...times(19, 100), 600], 30)).toBe("none");
});

test("STAT-007 only the first and the last of as many as the average takes are compared", () => {
  const values = [...times(30, 100), ...times(140, 500), ...times(30, 100)];

  expect(changeOf(values, 30)).toBe("none");
  // With more than the ends, the middle would count.
  expect(changeOf([...times(30, 100), ...times(140, 100), ...times(30, 200)], 30)).toBe("up");
});

test("STAT-007 another number of the average compares as many", () => {
  const values = [...times(10, 100), ...times(40, 200), ...times(10, 100), ...times(40, 200)];

  expect(changeOf(values, 10)).toBe("up");
  expect(changeOf(values, 50)).toBe("none");
});

test("STAT-007 STAT-011 nineteen values have no halves to compare, and twenty do", () => {
  expect(halvesOf([...times(9, 100), ...times(10, 200)]).change).toEqual({ needed: 20 });
  expect(halvesOf([...times(10, 100), ...times(10, 200)])).toEqual({ change: "up", first: 100, last: 200 });
});

test("STAT-007 STAT-011 the halves take a difference of five and not one of just under", () => {
  expect(halvesOf([...times(10, 100), ...times(10, 104.9)]).change).toBe("none");
  expect(halvesOf([...times(10, 100), ...times(10, 105)]).change).toBe("up");
});

test("STAT-007 STAT-011 a difference within three standard errors of the halves is none", () => {
  expect(halvesOf([...times(10, 100), ...spread(10, 100, 160)]).change).toBe("none");
});

test("STAT-007 STAT-011 the halves tell a rise and a fall with both averages", () => {
  expect(halvesOf([...spread(10, 95, 105), ...spread(10, 135, 145)])).toEqual({ change: "up", first: 100, last: 140 });
  expect(halvesOf([...spread(10, 135, 145), ...spread(10, 95, 105)])).toEqual({ change: "down", first: 140, last: 100 });
});

test("STAT-007 STAT-011 the halves take all values, more than an average takes, and leave the middle of an odd number out", () => {
  const long = [...times(60, 100), ...times(60, 200)];
  expect(halvesOf(long)).toEqual({ change: "up", first: 100, last: 200 });
  expect(halvesOf([...times(10, 100), 900, ...times(10, 110)])).toEqual({ change: "up", first: 100, last: 110 });
});
