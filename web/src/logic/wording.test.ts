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

// Every message that quiz.ts and score.ts can give on the screen of one reading session of a reader, and those that
// stand in its place.
const OF_A_SESSION: readonly MessageKey[] = [
  "scoreNone",
  "scoreOne",
  "scoreMany",
  "scorePartReading",
  "scorePartStreak",
  "scorePartSummary",
  "scorePartInferential",
  "scorePartWords",
  "scorePartRightAnswers",
  "scorePartExtra",
  "scoreLimited",
  "yourSummary",
  "findingsTitle",
  "findingMisunderstanding",
  "findingMissing",
  "bookSays",
  "bookSaysPage",
  "tellsYou",
  "tellsYouPage",
  "inferentialHint",
  "wordAgainHint",
  "wordAgainHintOther",
  "yourAnswerTag",
  "rightAnswerTag",
  "answerRight",
  "answerWrong",
  "collectionUnexplained",
  "generalMeaning",
  "questionsTitle",
  "questionNumber",
];

test("SCREEN-105 each message of a reading session that speaks to the reader has a counterpart about them", () => {
  const about = wordingAbout("Bookworm");
  const speaking = OF_A_SESSION.filter((key) => TO_YOU.en.test(en[key]) || TO_YOU.nl.test(nl[key]));
  expect(speaking).not.toEqual([]);

  for (const key of [...speaking, "answerRight", "answerWrong"] as const) {
    const { message } = about({ message: key, values: {} });

    expect(message, key).not.toBe(key);
    expect(en[message], key).not.toMatch(TO_YOU.en);
    expect(nl[message], key).not.toMatch(TO_YOU.nl);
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
