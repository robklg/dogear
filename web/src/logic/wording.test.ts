import { expect, test } from "vitest";

import { en, type MessageKey } from "../messages/en";
import { nl } from "../messages/nl";
import { graphs } from "./graphs";
import { ownWording, wordingAbout } from "./wording";

// Every message that the statistics over time can give (shownOverTime).
const OVER_TIME: readonly MessageKey[] = [
  ...graphs.flatMap((graph) => [
    graph.title,
    graph.hint,
    ...graph.panels.flatMap((panel) =>
      panel.draws === "average" ? [panel.title, panel.name, panel.up, panel.down] : [panel.title, panel.name],
    ),
  ]),
  "changeNone",
  "changeTooFew",
  "graphTooFew",
  "graphWordsYear",
  "graphWordsYearOne",
  "graphAverage",
  "graphBook",
  "graphBookOther",
  "weeksTitle",
  "weeksNow",
  "weeksReadingTime",
  "weeksDaysRead",
  "graphBooksTitle",
  "lineName",
  "barsName",
  "statisticDayRead",
  "statisticDaysRead",
  "statisticReadingTime",
];

/** A whole word that speaks to the person who looks. */
const TO_YOU = { en: /\b(you|your|yours)\b/i, nl: /\b(je|jij|jou|jouw|jullie)\b/i };

test("SCREEN-101 each message of the graphs that speaks to the reader has a counterpart about them", () => {
  const about = wordingAbout("Bookworm");
  const speaking = OVER_TIME.filter((key) => TO_YOU.en.test(en[key]) || TO_YOU.nl.test(nl[key]));
  expect(speaking).not.toEqual([]);

  for (const key of speaking) {
    const { message, values } = about({ message: key, values: { count: "3" } });

    expect(message, key).not.toBe(key);
    expect(en[message], key).not.toMatch(TO_YOU.en);
    expect(nl[message], key).not.toMatch(TO_YOU.nl);
    expect(values, key).toEqual({ count: "3", reader: "Bookworm" });
  }
});

test("SCREEN-101 a message without a counterpart, and each message for the reader themselves, stays", () => {
  const line = { message: "changeNone", values: {} } as const;

  expect(wordingAbout("Bookworm")(line)).toEqual(line);
  expect(ownWording({ message: "graphAverage", values: { count: "3" } })).toEqual({
    message: "graphAverage",
    values: { count: "3" },
  });
});
