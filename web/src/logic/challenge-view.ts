// What the screens say of a challenge: a decision on the challenge of the core server, the date of the device and the
// books that the device holds.
import type { MessageKey } from "../messages";
import { numberAsFigure } from "./format";
import type { Challenge, WordQuestion } from "./ports";
import type { Line } from "./progress";
import { shownWordQuestion, type ShownQuestion } from "./quiz";
import { statisticsOf, type ShownStatistic, type StatisticKey } from "./statistics";
import { dayAndMonth } from "./year";

const kinds = ["reading_speed", "weekly_reading_time", "earlier_words"] as const;
const states = ["offered", "accepted", "met"] as const;

type Kind = (typeof kinds)[number];

/** A challenge of a kind and a state that the app knows. */
export interface KnownChallenge extends Challenge {
  readonly kind: Kind;
  readonly state: (typeof states)[number];
}

/** What the reader mostly does, as a statistic under its heading. */
export interface UsualNumber {
  readonly heading: MessageKey;
  readonly statistics: readonly ShownStatistic[];
}

/** What the challenge screen shows. */
export type ChallengeView =
  /** Nothing is known yet: the core server has not answered, or cannot be reached. */
  | { readonly kind: "awaited" }
  | { readonly kind: "unreachable" }
  | { readonly kind: "none" }
  | {
      readonly kind: "offered";
      readonly task: Line;
      /** How it counts, where that needs saying (SCREEN-081). */
      readonly rule: MessageKey | null;
      readonly usual: UsualNumber | null;
      readonly earns: Line;
      readonly until: Line;
      readonly canPostpone: boolean;
    }
  | {
      readonly kind: "running";
      readonly task: Line;
      readonly rule: MessageKey | null;
      readonly progress: Line | null;
      readonly until: Line;
      /** The book to read in, or null where any book serves. */
      readonly bookId: string | null;
    }
  | { readonly kind: "question"; readonly id: string; readonly question: ShownQuestion }
  /** A check whose questions all have an answer, and that is not met. */
  | { readonly kind: "checked"; readonly result: Line }
  | { readonly kind: "met"; readonly earned: Line; readonly result: Line | null };

export interface ViewContext {
  /** The date of the device, as `YYYY-MM-DD`. */
  readonly today: string;
  readonly locale: string;
  readonly titleOf: (bookId: string) => string | null;
  readonly languageOf: (bookId: string) => string | null;
  /** The question that the reader answered and has not gone on from, or null. */
  readonly staying: string | null;
}

/** What the reader did on this visit of the challenge screen. */
export interface Visit extends Pick<ViewContext, "staying"> {
  /** The challenge of which the reader answered a question, or null. */
  readonly answeredIn: string | null;
}

const NO_VISIT: Visit = { staying: null, answeredIn: null };

function isOneOf<Value extends string>(values: readonly Value[], value: string): value is Value {
  return values.some((known) => known === value);
}

function hasKnownShape(challenge: Challenge): challenge is KnownChallenge {
  return isOneOf(kinds, challenge.kind) && isOneOf(states, challenge.state);
}

// A speed challenge without its book cannot be met and has no title (CHAL-014).
function hasItsBook({ kind, bookId }: KnownChallenge, titleOf: ViewContext["titleOf"]): boolean {
  return kind !== "reading_speed" || (bookId !== undefined && titleOf(bookId) !== null);
}

/**
 * A check that the reader is answering when its run ends shows the answered question, and its count once
 * every question has an answer: the core server takes an answer also after the last day.
 */
function isBeingAnswered(challenge: KnownChallenge, { staying, answeredIn }: Visit): boolean {
  const holdsStaying = challenge.questions?.some(({ id }) => id === staying) === true;
  return holdsStaying || (challenge.id === answeredIn && isFinishedUnmet(challenge));
}

/** An offer and a run show up to their last day, and a met challenge until the core server tells it no more. */
function isCurrent(challenge: KnownChallenge, today: string, visit: Visit): boolean {
  return challenge.state === "met" || today <= challenge.lastDay || isBeingAnswered(challenge, visit);
}

/** The challenge that the app shows at all, or null. */
export function shownChallenge(
  challenge: Challenge | undefined,
  { today, titleOf }: Pick<ViewContext, "today" | "titleOf">,
  visit: Visit = NO_VISIT,
): KnownChallenge | null {
  const isShown =
    challenge !== undefined &&
    hasKnownShape(challenge) &&
    hasItsBook(challenge, titleOf) &&
    isCurrent(challenge, today, visit);
  return isShown ? challenge : null;
}

function isAnswered({ chosenOption }: WordQuestion): boolean {
  return chosenOption !== undefined;
}

/** A check that is over for the reader and earned nothing. No other screen shows anything of it. */
export function isFinishedUnmet({ state, questions = [] }: KnownChallenge): boolean {
  return state === "accepted" && questions.length > 0 && questions.every(isAnswered);
}

function resultOf(questions: readonly WordQuestion[], locale: string): Line {
  const right = questions.filter((question) => question.chosenOption === question.rightOption).length;
  const total = numberAsFigure(questions.length, locale);
  return right === questions.length
    ? { message: "challengeCheckAll", values: { total } }
    : { message: "challengeCheckSome", values: { right: numberAsFigure(right, locale), total } };
}

const TASKS: Readonly<Record<Kind, MessageKey>> = {
  reading_speed: "challengeSpeed",
  weekly_reading_time: "challengeWeek",
  earlier_words: "challengeWords",
};

function taskOf({ kind, target, bookId = "" }: KnownChallenge, { locale, titleOf }: ViewContext): Line {
  const values = { target: numberAsFigure(target, locale) };
  return {
    message: TASKS[kind],
    values: kind === "reading_speed" ? { ...values, title: titleOf(bookId) ?? "" } : values,
  };
}

function ruleOf({ kind }: KnownChallenge): MessageKey | null {
  return kind === "reading_speed" ? "challengeSpeedCounts" : null;
}

const USUAL: Readonly<Partial<Record<Kind, { readonly heading: MessageKey; readonly key: StatisticKey }>>> = {
  reading_speed: { heading: "challengeUsualSpeed", key: "reading_speed" },
  weekly_reading_time: { heading: "challengeUsualWeek", key: "reading_minutes" },
};

function usualOf({ kind, usual }: KnownChallenge, locale: string): UsualNumber | null {
  const entry = USUAL[kind];
  return entry === undefined || usual === undefined
    ? null
    : {
        heading: entry.heading,
        statistics: statisticsOf([{ key: entry.key, value: usual }], [entry.key], locale),
      };
}

// The lines of how far the reader is. A check of words has none. The screen of the challenge has its
// title above the line; the screen of a submitted reading session has to name the challenge.
interface ProgressKeys {
  readonly onScreen: MessageKey;
  readonly soFar: MessageKey;
  readonly runs: MessageKey;
}

const PROGRESS: Readonly<Partial<Record<Kind, ProgressKeys>>> = {
  reading_speed: { onScreen: "challengeSpeedOnScreen", soFar: "challengeSpeedSoFar", runs: "challengeSpeedRuns" },
  weekly_reading_time: { onScreen: "challengeWeekOnScreen", soFar: "challengeWeekSoFar", runs: "challengeWeekRuns" },
};

function progressOf(
  { kind, target, progress }: KnownChallenge,
  locale: string,
  where: "onScreen" | "soFar",
): Line | null {
  const entry = PROGRESS[kind];
  return entry === undefined || progress === undefined
    ? null
    : {
        message: entry[where],
        values: { progress: numberAsFigure(progress, locale), target: numberAsFigure(target, locale) },
      };
}

function offeredView(challenge: KnownChallenge, context: ViewContext): ChallengeView {
  const { lastDay, points } = challenge;
  const { today, locale } = context;
  // After its last day a postponed offer would not show again.
  const isLastDay = today >= lastDay;
  return {
    kind: "offered",
    task: taskOf(challenge, context),
    rule: ruleOf(challenge),
    usual: usualOf(challenge, locale),
    earns: { message: "challengeEarns", values: { count: numberAsFigure(points, locale) } },
    until: isLastDay
      ? { message: "challengeSayToday", values: {} }
      : { message: "challengeSayUntil", values: { day: dayAndMonth(lastDay, locale) } },
    canPostpone: !isLastDay,
  };
}

function runningView(challenge: KnownChallenge, context: ViewContext): ChallengeView {
  const { lastDay, bookId = null } = challenge;
  const { today, locale } = context;
  return {
    kind: "running",
    task: taskOf(challenge, context),
    rule: ruleOf(challenge),
    progress: progressOf(challenge, locale, "onScreen"),
    until:
      today >= lastDay
        ? { message: "challengeRunsToday", values: {} }
        : { message: "challengeRunsUntil", values: { day: dayAndMonth(lastDay, locale) } },
    bookId,
  };
}

/** The question of a check to show: the one just answered, else the first open one up to the last day. */
function questionView({ questions = [], lastDay }: KnownChallenge, context: ViewContext): ChallengeView | null {
  const { today, staying } = context;
  const question =
    questions.find(({ id }) => id === staying) ??
    (today <= lastDay ? questions.find((open) => !isAnswered(open)) : undefined);
  if (question === undefined) {
    return null;
  }
  const at = { place: questions.indexOf(question), count: questions.length };
  return { kind: "question", id: question.id, question: shownWordQuestion(question, question.chosenOption, at, context) };
}

function metView({ kind, points, questions = [] }: KnownChallenge, { locale }: ViewContext): ChallengeView {
  return {
    kind: "met",
    earned: { message: "challengeEarned", values: { count: numberAsFigure(points, locale) } },
    result: kind === "earlier_words" && questions.length > 0 ? resultOf(questions, locale) : null,
  };
}

function acceptedView(challenge: KnownChallenge, context: ViewContext): ChallengeView {
  const question = questionView(challenge, context);
  if (question !== null) {
    return question;
  }
  if (challenge.state === "met") {
    return metView(challenge, context);
  }
  return isFinishedUnmet(challenge)
    ? { kind: "checked", result: resultOf(challenge.questions ?? [], context.locale) }
    : runningView(challenge, context);
}

/** What the challenge screen shows of a challenge that the app shows. */
export function viewOf(challenge: KnownChallenge, context: ViewContext): ChallengeView {
  return challenge.state === "offered" ? offeredView(challenge, context) : acceptedView(challenge, context);
}

const BOOKS_LINES: Readonly<Record<KnownChallenge["state"], MessageKey>> = {
  offered: "challengeLineOffered",
  accepted: "challengeLineRunning",
  met: "challengeLineMet",
};

/** The one quiet line of the books screen (SCREEN-078), or null. */
export function booksLineOf(challenge: KnownChallenge | null, isOpened: boolean): Line | null {
  if (challenge === null || isFinishedUnmet(challenge) || (challenge.state === "met" && isOpened)) {
    return null;
  }
  return { message: BOOKS_LINES[challenge.state], values: {} };
}

/** What the book screen says above the action to start (SCREEN-079), or null. */
export function bookLineOf(challenge: KnownChallenge | null, bookId: string | null, locale: string): Line | null {
  const isTold =
    challenge?.kind === "reading_speed" && challenge.state === "accepted" && challenge.bookId === bookId;
  return isTold
    ? { message: "challengeBookLine", values: { target: numberAsFigure(challenge.target, locale) } }
    : null;
}

/** What the screen of a submitted reading session says of a challenge that reading moves (SCREEN-080), or null. */
export function submittedLineOf(challenge: KnownChallenge | null, isOpened: boolean, locale: string): Line | null {
  const entry = challenge === null ? undefined : PROGRESS[challenge.kind];
  if (challenge === null || entry === undefined || challenge.state === "offered") {
    return null;
  }
  if (challenge.state === "met") {
    return isOpened ? null : { message: "challengeLineMet", values: {} };
  }
  return (
    progressOf(challenge, locale, "soFar") ?? {
      message: entry.runs,
      values: { target: numberAsFigure(challenge.target, locale) },
    }
  );
}
