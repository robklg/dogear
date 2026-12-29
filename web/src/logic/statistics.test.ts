import { expect, test } from "vitest";

import { en } from "../messages/en";
import { nl } from "../messages/nl";
import { bookStatistics, celebrationStatistics, statisticKeys, statisticsOf } from "./statistics";

const answer = [
  { key: "pages", value: 41 },
  { key: "reading_sessions", value: 3 },
  { key: "reading_minutes", value: 65 },
];

test("SCREEN-043 the statistics come in the order of the list, without one that the answer lacks", () => {
  expect(statisticsOf(answer, ["reading_sessions", "points", "pages"], "en")).toEqual([
    { key: "reading_sessions", value: "3", name: "statisticReadingSessions" },
    { key: "pages", value: "41", name: "statisticPages" },
  ]);
});

test("SCREEN-088 the celebration shows the days, the reading sessions, the pages each time, the time, the dog-ears and the words", () => {
  const read = [
    { key: "reading_sessions", value: 3 },
    { key: "reading_minutes", value: 65 },
    { key: "pages", value: 41 },
    { key: "points", value: 120 },
    { key: "days_read", value: 2 },
    { key: "average_pages", value: 14 },
    { key: "words_learned", value: 4 },
  ];

  expect(statisticsOf(read, celebrationStatistics, "en").map(({ name, value }) => `${value} ${en[name]}`)).toEqual([
    "2 days read",
    "3 reading sessions",
    "14 pages each time",
    "1 hr 5 min reading time",
    "120 dog-ears",
    "4 words learned",
  ]);
});

test("API-003 a statistic that the app has no name for is not shown", () => {
  const later = [{ key: "words_a_minute", value: 90 }, { key: "constructor", value: 1 }, ...answer];

  expect(statisticsOf(later, bookStatistics, "en")).toEqual(statisticsOf(answer, bookStatistics, "en"));
});

test("SCREEN-043 one of a thing has its own name", () => {
  const ones = statisticKeys.map((key) => ({ key, value: 1 }));

  expect(statisticsOf(ones, statisticKeys, "en").map(({ name }) => en[name])).toEqual([
    "reading session",
    "reading time",
    "page",
    "page each time",
    "dog-ear",
    "words a minute",
    "understanding",
    "right answers",
    "day read",
    "word learned",
    "unknown word",
    "unknown words per 1,000 words",
  ]);
});

test.each([
  ["en", 65, "1 hr 5 min"],
  ["en", 0, "0 min"],
  ["en", 120, "2 hr"],
  ["nl", 65, "1 uur, 5 min"],
] as const)("SCREEN-043 the reading time in %s of %i minutes reads %s", (locale, value, shown) => {
  expect(statisticsOf([{ key: "reading_minutes", value }], ["reading_minutes"], locale)).toMatchObject([{ value: shown }]);
});

test("SCREEN-043 every statistic has a name in each language", () => {
  for (const value of [1, 2]) {
    const all = statisticsOf(statisticKeys.map((key) => ({ key, value })), statisticKeys, "nl");
    expect(all).toHaveLength(statisticKeys.length);
    for (const { name } of all) {
      expect(en[name]).not.toBe("");
      expect(nl[name]).not.toBe("");
    }
  }
});
