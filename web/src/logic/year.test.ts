import { expect, test } from "vitest";

import { monthsOf, placeOf, yearUpTo } from "./year";

test("the year is the 52 weeks up to and with this one, from a Monday to a Sunday", () => {
  // A Saturday.
  expect(yearUpTo("2026-03-14")).toEqual({ first: "2025-03-17", last: "2026-03-15" });
});

test("a Monday begins the last week, and a Sunday ends it", () => {
  expect(yearUpTo("2026-03-09")).toEqual({ first: "2025-03-17", last: "2026-03-15" });
  expect(yearUpTo("2026-03-15")).toEqual({ first: "2025-03-17", last: "2026-03-15" });
});

test("the first day stands at the start and the last at the end", () => {
  const year = yearUpTo("2026-03-14");

  expect(placeOf("2025-03-17", year)).toBe(0);
  expect(placeOf("2026-03-15", year)).toBe(1);
  expect(placeOf("2025-03-16", year)).toBeNull();
  expect(placeOf("2026-03-16", year)).toBeNull();
});

test("a day after today within this week stays", () => {
  expect(placeOf("2026-03-15", yearUpTo("2026-03-09"))).toBe(1);
});

test("29 February is a day of the year", () => {
  const year = yearUpTo("2028-03-01");

  const before = placeOf("2028-02-28", year) ?? 0;
  const leap = placeOf("2028-02-29", year) ?? 0;
  const after = placeOf("2028-03-01", year) ?? 0;

  expect(leap - before).toBeCloseTo(1 / 363);
  expect(after - leap).toBeCloseTo(1 / 363);
});

test("the months of the axis are January, April, July and October at their first day", () => {
  const year = yearUpTo("2026-03-14");

  const months = monthsOf(year, "en");

  expect(months.map(({ name }) => name)).toEqual(["Apr", "Jul", "Oct", "Jan"]);
  expect(months[0]?.place).toBeCloseTo(placeOf("2025-04-01", year) ?? 0);
  expect(monthsOf(year, "nl").map(({ name }) => name)).toEqual(["apr", "jul", "okt", "jan"]);
});

test("a month too near the right edge has no name", () => {
  // The year ends on 5 April 2026, five days after 1 April.
  expect(monthsOf(yearUpTo("2026-04-01"), "en").map(({ name }) => name)).toEqual(["Jul", "Oct", "Jan"]);
});
