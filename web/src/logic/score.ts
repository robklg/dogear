// The score of one reading session as a person reads it: the sentence, each
// part and what to know about the limit of the day. The core server derives it.
import type { MessageKey } from "../messages";
import { numberAsFigure } from "./format";
import type { Earned } from "./ports";
import type { Line } from "./progress";
import type { ShownStatistic } from "./statistics";

export interface ShownScore {
  readonly line: Line;
  /** Each part as a number with its name. */
  readonly parts: readonly ShownStatistic[];
  /** That the limit of the day cut a part, or null. */
  readonly note: MessageKey | null;
}

const partNames: ReadonlyMap<string, MessageKey> = new Map([
  ["reading", "scorePartReading"],
  ["streak", "scorePartStreak"],
  ["summary", "scorePartSummary"],
  ["inferential_questions", "scorePartInferential"],
  ["unknown_words", "scorePartWords"],
  ["right_answers", "scorePartRightAnswers"],
]);

function sentenceOf(points: number): MessageKey {
  if (points === 0) {
    return "scoreNone";
  }
  return points === 1 ? "scoreOne" : "scoreMany";
}

/** Null where there is no score, and where it is still to come: no points and no part. */
export function scoreOf(earned: Earned | undefined, locale: string): ShownScore | null {
  if (earned === undefined || (earned.points === 0 && earned.parts.length === 0)) {
    return null;
  }
  const { points, parts } = earned;
  return {
    line: { message: sentenceOf(points), values: { count: numberAsFigure(points, locale) } },
    parts: parts.map((part) => ({
      key: part.key,
      value: numberAsFigure(part.points, locale),
      name: partNames.get(part.key) ?? "scorePartExtra",
    })),
    note: parts.some((part) => part.limited === true) ? "scoreLimited" : null,
  };
}
