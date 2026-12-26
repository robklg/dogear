// The questions and the score of a handed-in reading session, as the stand-ins
// for the core server give them: the questions of the fixed LLM provider of a
// local assessment worker, and the score of server/derived.
import type { Question, ReadingSession, ReadingTime, Score, SummaryFinding } from "../api/generated/client.schemas";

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

/** Asked after the basic ones where the reading session holds the goal comprehension. */
export const INFERENTIAL_QUESTIONS: readonly Question[] = [
  {
    id: "00000000-0000-4000-8000-0000000000f4",
    text: "Why did the fox ask the crow to sing?",
    options: ["To get the cheese", "To learn a song", "To make a friend"],
    rightOption: 0,
    quote: "The fox asked the crow to sing.",
    page: 2,
  },
  {
    id: "00000000-0000-4000-8000-0000000000f5",
    text: "How did the crow feel when the fox praised it?",
    options: ["Proud", "Sad", "Angry"],
    rightOption: 0,
    quote: "The crow opened its beak to show its voice.",
    page: 3,
  },
];

/** What the stand-ins find in every summary. */
const FINDINGS: readonly SummaryFinding[] = [
  {
    kind: "misunderstanding",
    text: "The crow did not give the cheese away. It fell when the crow opened its beak.",
    quote: "The cheese fell to the ground.",
    page: 3,
  },
  {
    kind: "missing",
    text: "The fox asked the crow to sing.",
    quote: "The fox asked the crow to sing.",
    page: 2,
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
  /** The basic questions. Missing until the assessment worker answered. */
  readonly questions?: readonly Question[] | undefined;
  readonly inferentialQuestions?: readonly Question[] | undefined;
  /** The words of its pages. */
  readonly words: number;
  /** The minutes that its reader stated, if any. */
  readonly stated?: number | undefined;
}

export function isOpen(questions: readonly Question[] = []): boolean {
  return questions.some((question) => question.chosenOption === undefined);
}

/** From 0 to 100, once every basic question of a reading session with questions is answered. */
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

// The stand-ins ask only about a timer of more than an hour, so that a short page does not start the
// question in every trial. server/derived judges by the speed of the reader and their age.
const WORDS_PER_MINUTE = 100;
const LONG_TIMER_MINUTES = 60;

function timerMinutes({ startedAt, stoppedAt = startedAt }: ReadingSession): number {
  return (Date.parse(stoppedAt) - Date.parse(startedAt)) / 60_000;
}

/** The reading time that the score counts, from the words that are read so far. */
function countedTime({ readingSession, isUntold, words, stated }: Scored): ReadingTime {
  if (stated !== undefined) {
    return { minutes: stated, asked: false };
  }
  const timer = Math.floor(timerMinutes(readingSession));
  const likely = Math.ceil(words / WORDS_PER_MINUTE);
  // While the words of a long timer are still to come, they count as none, so the stars only go up.
  const isJudged = words > 0 || isUntold;
  const ranFarLonger = isJudged && timer > LONG_TIMER_MINUTES && timer > 3 * likely;
  return { minutes: ranFarLonger ? likely : timer, asked: ranFarLonger };
}

/** The minutes that the score counts, also while a photo can still come. */
export function countedMinutes(scored: Scored): number {
  return countedTime(scored).minutes;
}

/** The reading time that is told: none while a photo can still come and the reader stated none. */
export function readingTimeOf(scored: Scored): ReadingTime | undefined {
  return scored.isUntold && scored.stated === undefined ? undefined : countedTime(scored);
}

export function scoreOf(scored: Scored): Score {
  const { hasPages, isUntold, inPoints, questions } = scored;
  const { minutes } = countedTime(scored);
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
  const { questions = [], inferentialQuestions = [] } = scored;
  const readingTime = readingTimeOf(scored);
  // Without a question the assessment found nothing to tell.
  const isTold =
    scored.readingSession.summary !== undefined &&
    questions.length > 0 &&
    !isOpen([...questions, ...inferentialQuestions]);
  return {
    ...(readingTime === undefined ? {} : { readingTime }),
    ...(questions.length === 0 ? {} : { questions: [...questions] }),
    ...(inferentialQuestions.length === 0 ? {} : { inferentialQuestions: [...inferentialQuestions] }),
    ...(isTold ? { summaryFindings: [...FINDINGS] } : {}),
    questionsAwaited: isAwaited(scored),
    score: scoreOf(scored),
  };
}
