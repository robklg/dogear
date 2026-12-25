// The questions on one handed-in reading session, and its score.
import { computed, effect, signal, type ReadonlySignal } from "@preact/signals";

import type { MessageKey } from "../messages";
import type { DeviceReadingSession, PendingWrite } from "./device-record";
import type { Line } from "./progress";
import type { Question, ReadingSessionReads, RecordedReadingSession, Scheduler, Score } from "./ports";
import type { HeldAnswer, HeldReadingTime } from "./quiz-record";
import { createRead, type ReadState } from "./read";

/** How far the questions of the reading session have come. */
export type QuizState =
  /** No reading session to read, or one that gets no questions. */
  | "none"
  /** The questions are being made, or the core server has not answered. */
  | "awaited"
  | "open"
  | "answered";

/** An option of a question, and after the answer whether it is the right one or the one the reader took. */
export interface ShownOption {
  readonly text: string;
  readonly mark: "none" | "right" | "chosen";
}

/** The question that the screen shows. */
export interface ShownQuestion {
  readonly number: string;
  readonly count: string;
  readonly text: string;
  readonly options: readonly ShownOption[];
  /** Whether the answer was right, or null while there is none. */
  readonly result: Line | null;
  /** What introduces the sentence of the book. */
  readonly source: Line;
  readonly quote: string;
}

// The functions are properties, so a component can pass one on as a handler.
export interface Quiz {
  readonly state: ReadonlySignal<QuizState>;
  /** What to say of questions that are awaited or ready to answer, or null. */
  readonly notice: ReadonlySignal<MessageKey | null>;
  /** The stars or points, or null while the core server has not told them. */
  readonly score: ReadonlySignal<Line | null>;
  /** The question to show: the one just answered, else the first without an answer. */
  readonly question: ReadonlySignal<ShownQuestion | null>;
  /** Answer the shown question with the option at this place. */
  readonly choose: (option: number) => void;
  /** Go on from an answered question. */
  readonly next: () => void;
  /** The reading session as the core server last answered it, or null. */
  readonly recorded: ReadonlySignal<RecordedReadingSession | null>;
  /** Ask now, because the reader wants to know. */
  readonly lookAgain: () => void;
  /** Ask now for what waits for a retry: when the network returns. */
  readonly wake: () => Promise<void>;
  /** Ask again: the reading session on the core server changed. */
  readonly refresh: () => Promise<void>;
}

export interface QuizPorts {
  readonly reads: ReadingSessionReads;
  readonly scheduler: Scheduler;
  /** The handed-in reading session to read, or null. */
  readonly readingSessionId: ReadonlySignal<string | null>;
  /** The answers that the core server has not answered. */
  readonly answered: ReadonlySignal<readonly HeldAnswer[]>;
  readonly answer: (readingSessionId: string, questionId: string, option: number) => void;
  /** The stated reading time that the core server confirmed last, or null. */
  readonly takenTime: ReadonlySignal<HeldReadingTime | null>;
  /** How many answers and stated reading times the core server has not answered. */
  readonly unsent: ReadonlySignal<number>;
  /** Whether the core server confirmed the sign-in of the account of the reading session. */
  readonly maySend: ReadonlySignal<boolean>;
  /** Whether the device is about to tell that the pages are complete, which changes what the answer would be. */
  readonly isTelling: ReadonlySignal<boolean>;
  /** Called when the core server answers a request with "not signed in". */
  readonly onNotSignedIn: () => void;
}

const SLOW_AFTER_MILLISECONDS = 30_000;

/** Whether the core server has answered the writes of the reading session up to its hand-in. */
export function isHandedIn(readingSessionId: string, outbox: readonly PendingWrite[]): boolean {
  return !outbox.some(
    (write) =>
      (write.kind === "start" || write.kind === "stop" || write.kind === "summary") &&
      write.readingSessionId === readingSessionId,
  );
}

/** The reading session whose screen says that it is submitted, or null. */
export function submittedShown(session: DeviceReadingSession): string | null {
  return session.kind === "submitted" && !session.left ? session.id : null;
}

/** The submitted reading session to read, or null. */
export function submissionToRead(session: DeviceReadingSession, outbox: readonly PendingWrite[]): string | null {
  return session.kind === "submitted" && isHandedIn(session.id, outbox) ? session.id : null;
}

function stateOf(
  read: ReadState,
  recorded: RecordedReadingSession | null,
  chosen: (question: Question) => number | undefined,
): QuizState {
  if (read.kind === "idle" || read.kind === "refused") {
    return "none";
  }
  const questions = recorded?.questions ?? [];
  if (questions.length > 0) {
    return questions.every((question) => chosen(question) !== undefined) ? "answered" : "open";
  }
  const isOver = recorded !== null && (recorded.state !== "completed" || recorded.questionsAwaited !== true);
  return isOver ? "none" : "awaited";
}

export function scoreLine({ unit, amount }: Score): Line {
  const values = { count: String(amount) };
  if (unit === "points") {
    return { message: "scorePoints", values };
  }
  return { message: amount === 1 ? "scoreOneStar" : "scoreStars", values };
}

function resultOf({ options, rightOption }: Question, chosen: number | undefined): Line | null {
  if (chosen === undefined) {
    return null;
  }
  return chosen === rightOption
    ? { message: "answerRight", values: {} }
    : { message: "answerWrong", values: { answer: options[rightOption] ?? "" } };
}

function markOf(place: number, rightOption: number, chosen: number | undefined): ShownOption["mark"] {
  if (chosen === undefined) {
    return "none";
  }
  if (place === rightOption) {
    return "right";
  }
  return place === chosen ? "chosen" : "none";
}

function shownOf(question: Question, chosen: number | undefined, number: number, count: number): ShownQuestion {
  const { text, options, rightOption, quote, page } = question;
  return {
    number: String(number),
    count: String(count),
    text,
    options: options.map((option, place) => ({ text: option, mark: markOf(place, rightOption, chosen) })),
    result: resultOf(question, chosen),
    source:
      page === undefined
        ? { message: "bookSays", values: {} }
        : { message: "bookSaysPage", values: { page: String(page) } },
    quote,
  };
}

export function createQuiz(ports: QuizPorts): Quiz {
  const read = createRead({
    scheduler: ports.scheduler,
    key: ports.readingSessionId,
    maySend: computed(() => ports.maySend.value && !ports.isTelling.value),
    request: ports.reads.getReadingSession,
    onNotSignedIn: ports.onNotSignedIn,
    // The questions are made some time after the hand-in, so a reading session that awaits them is asked for again.
    isFinal: ({ state, questionsAwaited }) => state !== "completed" || questionsAwaited !== true,
  });

  // The answers of this page, which count once the device no longer holds them and before the core server is read.
  const given = signal<ReadonlyMap<string, number>>(new Map());
  const chosen = computed(() => {
    const held = new Map(ports.answered.value.map((answer) => [answer.questionId, answer.option]));
    const ofPage = given.value;
    return (question: Question): number | undefined =>
      question.chosenOption ?? held.get(question.id) ?? ofPage.get(question.id);
  });

  const state = computed(() => stateOf(read.state.value, read.value.value, chosen.value));
  const isAwaited = computed(() => state.value === "awaited");
  const isSlow = signal(false);
  effect(() => {
    // Another reading session starts its own wait.
    const id = ports.readingSessionId.value;
    if (id === null || !isAwaited.value) {
      return undefined;
    }
    isSlow.value = false;
    return ports.scheduler.schedule(() => {
      isSlow.value = true;
    }, SLOW_AFTER_MILLISECONDS);
  });

  // The question that the reader answered and has not gone on from.
  const staying = signal<string | null>(null);
  const current = computed(() => {
    const questions = read.value.value?.questions ?? [];
    const chosenOf = chosen.value;
    return (
      questions.find(({ id }) => id === staying.value) ??
      questions.find((question) => chosenOf(question) === undefined) ??
      null
    );
  });

  ports.takenTime.subscribe((taken) => {
    const recorded = read.value.peek();
    if (taken !== null && recorded !== null && ports.readingSessionId.peek() === taken.readingSessionId) {
      read.update((value) => ({ ...(value ?? recorded), readingTime: { minutes: taken.minutes, asked: false } }));
    }
  });

  // An answer or a stated reading time that the core server took changes the score.
  let pending = ports.unsent.peek();
  ports.unsent.subscribe((count) => {
    const isTaken = count < pending;
    pending = count;
    if (isTaken) {
      void read.refresh();
    }
  });

  return {
    state,
    notice: computed(() => {
      const isUnheard = read.state.value.kind === "unreachable" || !ports.maySend.value;
      if (ports.readingSessionId.value !== null && read.value.value === null && isUnheard) {
        return "serverUnreachable";
      }
      if (!isAwaited.value) {
        return state.value === "open" ? "questionsReady" : null;
      }
      return isSlow.value ? "questionsSlow" : "questionsAwaited";
    }),
    score: computed(() => {
      const score = read.value.value?.score;
      return score === undefined ? null : scoreLine(score);
    }),
    question: computed(() => {
      const question = current.value;
      if (question === null) {
        return null;
      }
      const questions = read.value.value?.questions ?? [];
      return shownOf(question, chosen.value(question), questions.indexOf(question) + 1, questions.length);
    }),
    choose: (option) => {
      const id = ports.readingSessionId.peek();
      const question = current.peek();
      if (id === null || question === null || chosen.peek()(question) !== undefined) {
        return;
      }
      staying.value = question.id;
      given.value = new Map([...given.peek(), [question.id, option]]);
      ports.answer(id, question.id, option);
    },
    next: () => {
      staying.value = null;
    },
    recorded: read.value,
    lookAgain: () => {
      void read.refresh();
    },
    wake: read.wake,
    refresh: read.refresh,
  };
}
