// The questions and the score of a handed-in reading session, as the stand-ins
// for the core server give them: the questions of the fixed LLM provider of a
// local assessment worker, and the score of server/derived.
import type { Question, ReadingSession, Score } from "../api/generated/client.schemas";

export const QUESTIONS: readonly Question[] = [
  {
    id: "00000000-0000-4000-8000-0000000000f1",
    text: "Who had the piece of cheese?",
    options: ["The crow", "The fox", "A dog"],
    rightOption: 0,
    quote: "A crow sat in a tree with a piece of cheese.",
    page: 1,
  },
  {
    id: "00000000-0000-4000-8000-0000000000f2",
    text: "What did the fox ask the crow to do?",
    options: ["To fly", "To sing", "To sleep"],
    rightOption: 1,
    quote: "The fox asked the crow to sing.",
    page: 2,
  },
  {
    id: "00000000-0000-4000-8000-0000000000f3",
    text: "What fell when the crow opened its beak?",
    options: ["A feather", "A leaf", "The cheese"],
    rightOption: 2,
    quote: "The cheese fell to the ground.",
    page: 3,
  },
];

const MINUTES_PER_STAR = 5;
const POINTS_PER_STAR = 10;

export interface Scored {
  readonly readingSession: ReadingSession;
  /** Whether a page of it was read. */
  readonly hasPages: boolean;
  /** Whether the device has not told that the pages are complete, so a photo can still come. */
  readonly isUntold: boolean;
  /** Whether the score counts in points, as for the highest tier. */
  readonly inPoints: boolean;
  /** Missing until the assessment worker answered. */
  readonly questions?: readonly Question[] | undefined;
}

export function isOpen(questions: readonly Question[] = []): boolean {
  return questions.some((question) => question.chosenOption === undefined);
}

/** From 0 to 100, once every question of a reading session with questions is answered. */
function understandingOf(questions: readonly Question[] = []): number | undefined {
  if (questions.length === 0 || isOpen(questions)) {
    return undefined;
  }
  const wrong = questions.filter((question) => question.chosenOption !== question.rightOption).length;
  return Math.round(100 - (wrong * 100) / QUESTIONS.length);
}

function extraStars(understanding = 0): number {
  if (understanding >= 80) {
    return 2;
  }
  return understanding >= 60 ? 1 : 0;
}

/** Whether questions can still come. */
export function isAwaited({ hasPages, isUntold, questions }: Scored): boolean {
  return questions === undefined && (hasPages || isUntold);
}

export function scoreOf({ readingSession, hasPages, isUntold, inPoints, questions }: Scored): Score {
  const { startedAt, stoppedAt = startedAt } = readingSession;
  const minutes = (Date.parse(stoppedAt) - Date.parse(startedAt)) / 60_000;
  const understanding = understandingOf(questions);
  const forTime = Math.max(1, Math.floor(minutes / MINUTES_PER_STAR));
  const stars = hasPages || isUntold ? forTime + extraStars(understanding) : 1;
  return {
    unit: inPoints ? "points" : "stars",
    amount: inPoints ? stars * POINTS_PER_STAR : stars,
    ...(understanding === undefined ? {} : { understanding }),
  };
}

/** What a handed-in reading session tells of its questions and its score. */
export function quizOf(scored: Scored): Partial<ReadingSession> {
  const { questions } = scored;
  return {
    ...(questions === undefined || questions.length === 0 ? {} : { questions: [...questions] }),
    questionsAwaited: isAwaited(scored),
    score: scoreOf(scored),
  };
}
