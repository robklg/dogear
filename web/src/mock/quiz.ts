// The questions and the score of a handed-in reading session, as the stand-ins
// for the core server give them: the questions of the fixed LLM provider of a
// local assessment worker, and the score of server/derived.
import type {
  EarnedScore,
  Question,
  ReadingSession,
  ReadingTime,
  Score,
  ScorePart,
  Statistic,
  SummaryFinding,
  WordQuestion,
} from "../api/generated/client.schemas";
import { timerMilliseconds } from "./intervals";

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

// The numbers of server/derived/src/dogear_derived/score.py.
const READING_POINTS = 10;
const MINUTES_FOR_THEM = 5;
const MOST_MINUTES_A_DAY = 30;
const SUMMARY_POINTS = 15;
const INFERENTIAL_POINTS = 5;
const UNKNOWN_WORDS_POINTS = 5;
const POINTS_OF_A_RIGHT_ANSWER = 1;
const POINTS_OF_A_DAY_IN_A_STREAK = 5;
// That of server/derived/src/dogear_derived/streak.py.
const MINUTES_OF_A_STREAK_DAY = 15;

export interface ScoredDay {
  /** The full minutes that handed-in reading sessions count before it on that day. */
  readonly minutesBefore: number;
  /** Its part of the reading time. */
  readonly milliseconds: number;
  /** Whether it brings the day to a streak day, the day before being one (SCORE-007). */
  readonly earnsStreak: boolean;
}

export interface Scored {
  readonly readingSession: ReadingSession;
  /** Whether a page of it was read. */
  readonly hasPages: boolean;
  /** Whether the device has not told that the pages are complete, so a photo can still come. */
  readonly isUntold: boolean;
  /** What it has on each of its days, or undefined where it has none. */
  readonly days?: readonly ScoredDay[] | undefined;
  /** The basic questions. Missing until the assessment worker answered. */
  readonly questions?: readonly Question[] | undefined;
  readonly inferentialQuestions?: readonly Question[] | undefined;
  readonly wordQuestions?: readonly WordQuestion[] | undefined;
  /** Whether the hand-in of a reading session with the goal vocabulary told that the reader looked for words. */
  readonly lookedForWords?: boolean | undefined;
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

/** Whether questions can still come. */
export function isAwaited({ hasPages, isUntold, questions }: Scored): boolean {
  return questions === undefined && (hasPages || isUntold);
}

// The stand-ins ask only about a timer of more than an hour, so that a short page does not start the
// question in every trial. server/derived judges by the speed of the reader and their age.
const WORDS_PER_MINUTE = 100;
const LONG_TIMER_MINUTES = 60;

const MINUTE = 60_000;

function timerMinutes(readingSession: ReadingSession): number {
  return timerMilliseconds(readingSession) / MINUTE;
}

/** The reading time that the score counts, from the words that are read so far. */
function countedTime({ readingSession, isUntold, words, stated }: Scored): {
  readonly milliseconds: number;
  readonly asked: boolean;
} {
  if (stated !== undefined) {
    return { milliseconds: stated * MINUTE, asked: false };
  }
  const timer = Math.floor(timerMinutes(readingSession));
  const likely = Math.ceil(words / WORDS_PER_MINUTE);
  // While the words of a long timer are still to come, they count as none, so the points only go up.
  const isJudged = words > 0 || isUntold;
  const ranFarLonger = isJudged && timer > LONG_TIMER_MINUTES && timer > 3 * likely;
  return { milliseconds: ranFarLonger ? likely * MINUTE : timerMilliseconds(readingSession), asked: ranFarLonger };
}

export function countedMilliseconds(scored: Scored): number {
  return countedTime(scored).milliseconds;
}

/** The minutes that the score counts, also while a photo can still come. */
export function countedMinutes(scored: Scored): number {
  return Math.floor(countedMilliseconds(scored) / MINUTE);
}

/**
 * The reading time for a streak day and the days read: the timer while the reading session is not handed in, or
 * a photo of it can still come and no time is stated (SES-020), and else the time that counts.
 */
export function streakMilliseconds(scored: Scored): number {
  const { readingSession, isUntold, stated } = scored;
  return readingSession.state !== "completed" || (isUntold && stated === undefined)
    ? timerMilliseconds(readingSession)
    : countedMilliseconds(scored);
}

/** Whether this reading time of one day makes it a streak day. */
export function makesStreakDay(milliseconds: number): boolean {
  return milliseconds >= MINUTES_OF_A_STREAK_DAY * MINUTE;
}

/** The reading time that is told: none while a photo can still come and the reader stated none. */
export function readingTimeOf(scored: Scored): ReadingTime | undefined {
  return scored.isUntold && scored.stated === undefined
    ? undefined
    : { minutes: countedMinutes(scored), asked: countedTime(scored).asked };
}

/** The points of the reading minutes of a day so far, rounded down. */
function pointsOfDay(minutes: number): number {
  return Math.floor((Math.min(minutes, MOST_MINUTES_A_DAY) * READING_POINTS) / MINUTES_FOR_THEM);
}

/** The part of the reading time, or none while the time is not told and earns nothing yet. */
function readingPart(scored: Scored, days: readonly ScoredDay[]): readonly ScorePart[] {
  const minutes = days.map(({ minutesBefore, milliseconds }) => ({
    before: minutesBefore,
    own: Math.floor(milliseconds / MINUTE),
  }));
  const points = minutes.reduce((sum, { before, own }) => sum + pointsOfDay(before + own) - pointsOfDay(before), 0);
  if (points === 0 && readingTimeOf(scored) === undefined) {
    return [];
  }
  const limited = minutes.some(({ before, own }) => own > 0 && before + own > MOST_MINUTES_A_DAY);
  return [{ key: "reading", points, ...(limited ? { limited } : {}) }];
}

/** The extra of a day in a streak, for each day that the reading session brings to one. */
function streakPart(scored: Scored, days: readonly ScoredDay[]): readonly ScorePart[] {
  const earned = days.filter((day) => day.earnsStreak).length;
  // A reading time that can still change earns no extra.
  return earned > 0 && readingTimeOf(scored) !== undefined
    ? [{ key: "streak", points: earned * POINTS_OF_A_DAY_IN_A_STREAK }]
    : [];
}

/** What a handed-in reading session earned, or undefined where it has no day. */
export function earnedOf(scored: Scored): EarnedScore | undefined {
  const { days, readingSession, questions = [], inferentialQuestions = [] } = scored;
  if (days === undefined) {
    return undefined;
  }
  const isThoughtThrough = inferentialQuestions.length > 0 && !isOpen(inferentialQuestions);
  const right = [...questions, ...inferentialQuestions, ...(scored.wordQuestions ?? [])].filter(
    (question) => question.chosenOption === question.rightOption,
  ).length;
  const others: readonly ScorePart[] = [
    { key: "summary", points: readingSession.summary === undefined ? 0 : SUMMARY_POINTS },
    { key: "inferential_questions", points: isThoughtThrough ? INFERENTIAL_POINTS : 0 },
    { key: "unknown_words", points: scored.lookedForWords === true ? UNKNOWN_WORDS_POINTS : 0 },
    { key: "right_answers", points: right * POINTS_OF_A_RIGHT_ANSWER },
  ];
  const parts = [
    ...readingPart(scored, days),
    ...streakPart(scored, days),
    ...others.filter((part) => part.points > 0),
  ];
  return { points: parts.reduce((sum, part) => sum + part.points, 0), parts };
}

// Those of server/derived/src/dogear_derived/speed.py and score.py, for the statistics over time.
const FEWEST_WORDS_OF_A_SPEED = 100;
const MOST_WORDS_A_MINUTE = 600;
const LEAST_UNDERSTANDING_HELD = 60;

/** The words a minute that a reading session shows as progress, or undefined where it shows none (STAT-001). */
function measuredSpeed(scored: Scored, words: number): number | undefined {
  const { readingSession, stated, questions } = scored;
  const understanding = understandingOf(questions);
  const minutes = stated ?? timerMinutes(readingSession);
  const ranOn = stated === undefined && countedTime(scored).asked;
  if (understanding === undefined || understanding < LEAST_UNDERSTANDING_HELD) {
    return undefined;
  }
  if (words < FEWEST_WORDS_OF_A_SPEED || minutes < 1 || ranOn || words / minutes > MOST_WORDS_A_MINUTE) {
    return undefined;
  }
  return Math.round(words / minutes);
}

/** From 0 to 100, once every inferential question has its answer (STAT-002). */
function inferentialShare(questions: readonly Question[] = []): number | undefined {
  if (questions.length === 0 || isOpen(questions)) {
    return undefined;
  }
  const right = questions.filter((question) => question.chosenOption === question.rightOption).length;
  return Math.round((right * 100) / questions.length);
}

/**
 * The statistics of one reading session, those that it does not count for left out.
 * The words of its passage hold those of the missing pages too.
 */
export function statisticsOverTimeOf(scored: Scored, passageWords: number): Statistic[] {
  const values: readonly (readonly [string, number | undefined])[] = [
    ["reading_minutes", countedMinutes(scored)],
    ["reading_speed", measuredSpeed(scored, passageWords)],
    ["understanding", understandingOf(scored.questions)],
    ["right_inferential_answers", inferentialShare(scored.inferentialQuestions)],
  ];
  return values.flatMap(([key, value]) => (value === undefined ? [] : [{ key, value }]));
}

/** The score that an earlier version of the app reads, which needs one of at least 1. */
export function scoreOf(scored: Scored): Score {
  const understanding = understandingOf(scored.questions);
  return {
    unit: "points",
    amount: Math.max(1, earnedOf(scored)?.points ?? 0),
    ...(understanding === undefined ? {} : { understanding }),
  };
}

/** The property `earned`, which is left out where there is nothing to tell. */
export function earnedField(scored: Scored): Pick<ReadingSession, "earned"> {
  const earned = earnedOf(scored);
  return earned === undefined ? {} : { earned };
}

/** What a handed-in reading session tells of its questions and its score. */
export function quizOf(scored: Scored): Partial<ReadingSession> {
  const { questions = [], inferentialQuestions = [], wordQuestions = [] } = scored;
  const readingTime = readingTimeOf(scored);
  // Without a question the assessment found nothing to tell.
  const isTold =
    scored.readingSession.summary !== undefined &&
    questions.length > 0 &&
    !isOpen([...questions, ...inferentialQuestions, ...wordQuestions]);
  return {
    ...(readingTime === undefined ? {} : { readingTime }),
    ...(questions.length === 0 ? {} : { questions: [...questions] }),
    ...(inferentialQuestions.length === 0 ? {} : { inferentialQuestions: [...inferentialQuestions] }),
    ...(wordQuestions.length === 0 ? {} : { wordQuestions: [...wordQuestions] }),
    ...(isTold ? { summaryFindings: [...FINDINGS] } : {}),
    questionsAwaited: isAwaited(scored),
    score: scoreOf(scored),
    ...earnedField(scored),
  };
}
