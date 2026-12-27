import { describe, expect, test } from "vitest";

import { withOffset } from "../api/moment";
import { dayOf, stands, streakLine } from "./streak";

function until(lastDay: string): { readonly days: number; readonly lastDay: string } {
  return { days: 3, lastDay };
}

describe("STREAK-002 a streak stands until a day is missed", () => {
  test.each([
    ["today", "2026-03-14"],
    ["yesterday", "2026-03-13"],
    ["tomorrow, after a journey to the west", "2026-03-15"],
  ])("it stands where its last day is %s", (_, lastDay) => {
    expect(stands(until(lastDay), "2026-03-14")).toBe(true);
  });

  test("it does not stand where its last day is before yesterday", () => {
    expect(stands(until("2026-03-12"), "2026-03-14")).toBe(false);
  });

  test.each([
    ["the end of a month", "2026-04-30", "2026-05-01"],
    ["a new year", "2026-12-31", "2027-01-01"],
    ["29 February", "2028-02-29", "2028-03-01"],
  ])("yesterday is found over %s", (_, yesterday, today) => {
    expect(stands(until(yesterday), today)).toBe(true);
    expect(stands(until(yesterday), dayOf(new Date(`${today}T12:00`).getTime() + 24 * 60 * 60_000))).toBe(false);
  });

  test("the day of a moment is that of the calendar of the device", () => {
    expect(dayOf(new Date(2026, 2, 14, 23, 59, 59).getTime())).toBe("2026-03-14");
    expect(dayOf(new Date(2026, 2, 15, 0, 0, 1).getTime())).toBe("2026-03-15");
  });

  test("it is the date that a start sends", () => {
    for (const moment of ["2026-03-14T00:30:00.000Z", "2026-03-14T16:00:00.000Z", "2026-03-14T23:30:00.000Z"]) {
      const sent = withOffset(moment, -new Date(moment).getTimezoneOffset());
      expect(dayOf(Date.parse(moment))).toBe(sent.slice(0, 10));
    }
  });
});

test("SCREEN-061 one day and several days have their own sentence", () => {
  expect(streakLine({ days: 1, lastDay: "2026-03-14" }, "en")).toEqual({ message: "streakOne", values: { count: "1" } });
  expect(streakLine({ days: 4, lastDay: "2026-03-14" }, "en")).toEqual({ message: "streakMany", values: { count: "4" } });
});
