// What the device still has to tell of handed-in reading sessions: that the pages
// are complete, and the answers to questions. They are kept apart from the
// reading sessions, which leave the device while questions stay open.
import { isLanguageCode, type LanguageCode } from "./languages";
import { isRecord, isString } from "./shape";

/** Every photo of the reading session has its answer. */
export interface HeldCompletion {
  readonly readingSessionId: string;
  /** The app language, in which the questions are asked. */
  readonly language: LanguageCode;
}

export interface HeldAnswer {
  readonly readingSessionId: string;
  readonly questionId: string;
  /** The place of the chosen option among the options of the question. */
  readonly option: number;
}

export function completionOf(value: unknown): HeldCompletion | null {
  if (!isRecord(value)) {
    return null;
  }
  const { readingSessionId, language } = value;
  return isString(readingSessionId) && isLanguageCode(language) ? { readingSessionId, language } : null;
}

export function answerOf(value: unknown): HeldAnswer | null {
  if (!isRecord(value)) {
    return null;
  }
  const { readingSessionId, questionId, option } = value;
  return isString(readingSessionId) && isString(questionId) && typeof option === "number"
    ? { readingSessionId, questionId, option }
    : null;
}

export function isSameQuestion(one: HeldAnswer, other: HeldAnswer): boolean {
  return one.readingSessionId === other.readingSessionId && one.questionId === other.questionId;
}
