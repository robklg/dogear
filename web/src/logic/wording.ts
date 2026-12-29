// A line of the statistics over time speaks to the reader. A parent who looks at them reads each such line about
// the reader instead (SCREEN-101).
import type { MessageKey } from "../messages";
import type { Line } from "./progress";

/** The line for the person who looks. */
export type Wording = (line: Line) => Line;

export const ownWording: Wording = (line) => line;

const ABOUT: Readonly<Partial<Record<MessageKey, MessageKey>>> = {
  weeksTitle: "readerWeeksTitle",
  graphBooksTitle: "readerGraphBooksTitle",
  graphAverage: "readerGraphAverage",
  graphSpeedHint: "readerGraphSpeedHint",
  graphInferentialHint: "readerGraphInferentialHint",
  graphWordsHint: "readerGraphWordsHint",
  graphWordsYear: "readerGraphWordsYear",
  graphWordsYearOne: "readerGraphWordsYearOne",
  changeSpeedUp: "readerChangeSpeedUp",
  changeSpeedDown: "readerChangeSpeedDown",
  changeUnderstandingUp: "readerChangeUnderstandingUp",
  changeInferentialUp: "readerChangeInferentialUp",
};

export function wordingAbout(reader: string): Wording {
  return (line) => {
    const about = ABOUT[line.message];
    return about === undefined ? line : { message: about, values: { ...line.values, reader } };
  };
}
