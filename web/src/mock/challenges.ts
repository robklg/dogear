// The challenges as the stand-ins for the core server hold them. A stand-in copies no rule of when a
// challenge is offered: a test puts one into the household.
import type {
  Answer,
  Challenge,
  ChallengeAnswer,
  ChallengeDay,
  ChallengeOfDay,
  ProblemCode,
  WordQuestion,
} from "../api/generated/client.schemas";
import type { Challenge as HeldShape } from "../logic/ports";
import { dayOf } from "../logic/streak";

/** A challenge of an account, with what the reader said about it. */
export interface HeldChallenge {
  readonly accountId: string;
  /** With its questions, also before they are told. */
  readonly challenge: HeldShape;
  readonly postponedOn?: string;
  readonly skipped?: boolean;
}

/** What an operation makes of the challenges: the answer, and what to store in place of the held one. */
export type ChallengeStep =
  | { readonly refused: ProblemCode }
  | { readonly told: ChallengeOfDay; readonly held?: HeldChallenge };

/** The days of a run, the day of the acceptance included: dogear_derived/challenges.py. */
const DAYS_OF_A_RUN = 7;

function asContract({ questions, ...challenge }: HeldShape): Challenge {
  return {
    ...challenge,
    ...(challenge.state === "offered" || questions === undefined
      ? {}
      : { questions: questions.map((question): WordQuestion => ({ ...question, options: [...question.options] })) }),
  };
}

function isToldOn({ challenge, postponedOn, skipped }: HeldChallenge, day: string): boolean {
  if (skipped === true || postponedOn === day) {
    return false;
  }
  return challenge.state === "met" || day <= challenge.lastDay;
}

function told(held: HeldChallenge | undefined, day: string): ChallengeOfDay {
  return held === undefined || !isToldOn(held, day) ? {} : { challenge: asContract(held.challenge) };
}

/** The challenge of the day: the one that was put in last. */
export function challengeOfDay(
  challenges: readonly HeldChallenge[],
  accountId: string,
  { day }: ChallengeDay,
): ChallengeOfDay {
  return told(challenges.findLast((held) => held.accountId === accountId), day);
}

function lastDayOfRun(day: string): string {
  const date = new Date(`${day}T00:00:00.000Z`);
  date.setUTCDate(date.getUTCDate() + DAYS_OF_A_RUN - 1);
  return date.toISOString().slice(0, 10);
}

/** What an offer becomes with the answer of the reader. */
function answered(held: HeldChallenge, { choice }: ChallengeAnswer, day: string): HeldChallenge {
  switch (choice) {
    case "accepted":
      return { ...held, challenge: { ...held.challenge, state: "accepted", lastDay: lastDayOfRun(day) } };
    case "postponed":
      return { ...held, postponedOn: day };
    case "skipped":
      return { ...held, skipped: true };
  }
}

/** Whether the choice repeats the final answer that is recorded. */
function repeats({ challenge, skipped }: HeldChallenge, { choice }: ChallengeAnswer): boolean {
  return skipped === true ? choice === "skipped" : choice === "accepted" && challenge.state !== "offered";
}

export function answeredChallenge(held: HeldChallenge | undefined, answer: ChallengeAnswer): ChallengeStep {
  if (held === undefined) {
    return { refused: "challenge_unknown" };
  }
  const day = dayOf(Date.parse(answer.answeredAt));
  if (held.skipped === true || held.challenge.state !== "offered") {
    return repeats(held, answer) ? { told: told(held, day) } : { refused: "challenge_answered" };
  }
  const next = answered(held, answer, day);
  return { told: told(next, day), held: next };
}

/** The challenge with the answer to one of its questions: a check is met with `target` right answers. */
function withAnswer(challenge: HeldShape, questionId: string, option: number): HeldShape {
  const questions = (challenge.questions ?? []).map((question) =>
    question.id === questionId ? { ...question, chosenOption: option } : question,
  );
  const right = questions.filter((question) => question.chosenOption === question.rightOption).length;
  return { ...challenge, questions, progress: right, state: right >= challenge.target ? "met" : "accepted" };
}

export function answeredQuestion(
  held: HeldChallenge | undefined,
  questionId: string,
  { option }: Answer,
): ChallengeStep {
  if (held === undefined) {
    return { refused: "challenge_unknown" };
  }
  const question =
    held.challenge.state === "offered" ? undefined : held.challenge.questions?.find(({ id }) => id === questionId);
  if (question === undefined) {
    return { refused: "question_unknown" };
  }
  if (question.chosenOption !== undefined) {
    return question.chosenOption === option
      ? { told: { challenge: asContract(held.challenge) } }
      : { refused: "question_answered" };
  }
  const next = { ...held, challenge: withAnswer(held.challenge, questionId, option) };
  return { told: { challenge: asContract(next.challenge) }, held: next };
}

/** The points of the met challenges of an account (CHAL-009). */
export function pointsOfChallenges(challenges: readonly HeldChallenge[], accountId: string): number {
  return challenges
    .filter((held) => held.accountId === accountId && held.challenge.state === "met")
    .reduce((sum, held) => sum + held.challenge.points, 0);
}
