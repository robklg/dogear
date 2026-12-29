// The questions on one handed-in reading session, and its score.
import { computed, effect, signal, type ReadonlySignal } from "@preact/signals";

import { locale, type MessageKey } from "../messages";
import type { DeviceReadingSession, PendingWrite } from "./device-record";
import type { Line } from "./progress";
import type {
  Question,
  ReadingSessionReads,
  RecordedReadingSession,
  Scheduler,
  SummaryFinding,
  WordQuestion,
} from "./ports";
import type { HeldAnswer, HeldReadingTime } from "./quiz-record";
import { createRead, type ReadState } from "./read";
import { scoreOf, type ShownScore } from "./score";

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
  /** What to know before answering a question of this kind, or null. */
  readonly hint: MessageKey | null;
  /** The values of the placeholders of the hint, where it has some. */
  readonly hintValues?: Readonly<Record<string, string>>;
  /**
   * Present for a word question. Its sentence, where it has one, shows before the answer too, because it asks what
   * the word means there.
   */
  readonly aboutWord?: {
    /** The book language of the word and the sentence, or null where the app does not know it. */
    readonly language: string | null;
    /**
     * The explanation, once the question has its answer and where one is stored. A general one tells the usual
     * meaning of a word that the app found on no page.
     */
    readonly meaning: { readonly word: string; readonly explanation: string; readonly isGeneral: boolean } | null;
  };
  readonly options: readonly ShownOption[];
  /** Whether the answer was right, or null while there is none. */
  readonly result: Line | null;
  /** What introduces the sentence of the book, and the sentence. Both are null for a question without one. */
  readonly source: Line | null;
  readonly quote: string | null;
}

/** A finding about the summary, as the screens show it. */
export interface ShownFinding {
  /** The heading of its kind, or null for a kind that the app does not know. */
  readonly heading: MessageKey | null;
  readonly text: string;
  /** What introduces the sentence of the book. */
  readonly source: Line;
  readonly quote: string;
}

// The functions are properties, so a component can pass one on as a handler.
export interface Quiz {
  readonly state: ReadonlySignal<QuizState>;
  /** What to say of questions that are awaited or ready to answer, or null. */
  readonly notice: ReadonlySignal<MessageKey | null>;
  /** What the reading session earned, or null where the core server tells nothing. */
  readonly score: ReadonlySignal<ShownScore | null>;
  /** The question to show: the one just answered, else the first without an answer. */
  readonly question: ReadonlySignal<ShownQuestion | null>;
  /** What the summary got wrong or left out, as the core server last told it. */
  readonly findings: ReadonlySignal<readonly ShownFinding[]>;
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
  /** The title and the book language of a book that the device holds, or null. */
  readonly titleOf?: (bookId: string) => string | null;
  readonly languageOf?: (bookId: string) => string | null;
}

const SLOW_AFTER_MILLISECONDS = 30_000;

/** Whether the core server has answered the writes of the reading session up to its hand-in. */
export function isHandedIn(readingSessionId: string, outbox: readonly PendingWrite[]): boolean {
  return !outbox.some(
    (write) =>
      (write.kind === "start" || write.kind === "stop" || write.kind === "timer" || write.kind === "summary") &&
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

/** The questions of all kinds in the order to ask them: basic, inferential, then those about words. */
export function questionsOf(recorded: RecordedReadingSession | null): readonly Question[] {
  return [
    ...(recorded?.questions ?? []),
    ...(recorded?.inferentialQuestions ?? []),
    ...(recorded?.wordQuestions ?? []),
  ];
}

function stateOf(
  read: ReadState,
  recorded: RecordedReadingSession | null,
  chosen: (question: Question) => number | undefined,
): QuizState {
  if (read.kind === "idle" || read.kind === "refused") {
    return "none";
  }
  const questions = questionsOf(recorded);
  if (questions.length > 0) {
    return questions.every((question) => chosen(question) !== undefined) ? "answered" : "open";
  }
  const isOver = recorded !== null && (recorded.state !== "completed" || recorded.questionsAwaited !== true);
  return isOver ? "none" : "awaited";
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

// What introduces the sentence of the book: that it says the answer, or that it shows it.
const SAID = { page: "bookSaysPage", none: "bookSays" } as const;
const SHOWN = { page: "tellsYouPage", none: "tellsYou" } as const;

function sourceOf(words: typeof SAID | typeof SHOWN, page: number | undefined): Line {
  return page === undefined
    ? { message: words.none, values: {} }
    : { message: words.page, values: { page: String(page) } };
}

/** What the reading of a book tells of it, for a question about a word. */
export type BookOf = Pick<QuizPorts, "titleOf" | "languageOf">;

/** The hint and the word of a word question. A word of an earlier reading session is told with its book. */
function ofWord(
  { askedAgain, word, explanation, bookId, quote }: WordQuestion,
  chosen: number | undefined,
  { titleOf, languageOf }: BookOf,
): Pick<ShownQuestion, "hint" | "hintValues" | "aboutWord"> {
  const title = bookId === undefined ? null : (titleOf?.(bookId) ?? null);
  const hint: Pick<ShownQuestion, "hint" | "hintValues"> = !askedAgain
    ? { hint: null }
    : title === null
      ? { hint: "wordAgainHintOther" }
      : { hint: "wordAgainHint", hintValues: { title } };
  const isTold = chosen !== undefined && word !== undefined && explanation !== undefined;
  return {
    ...hint,
    aboutWord: {
      language: bookId === undefined ? null : (languageOf?.(bookId) ?? null),
      meaning: isTold ? { word, explanation, isGeneral: quote === "" } : null,
    },
  };
}

/**
 * A word question as a screen shows it at this place of so many, marked once it has its answer. The quiz and the check
 * of earlier words both show one.
 */
export function shownWordQuestion(
  question: WordQuestion,
  chosen: number | undefined,
  { place, count }: { readonly place: number; readonly count: number },
  book: BookOf,
): ShownQuestion {
  const { text, options, rightOption, quote, page } = question;
  return {
    number: String(place + 1),
    count: String(count),
    text,
    ...ofWord(question, chosen, book),
    options: options.map((option, at) => ({ text: option, mark: markOf(at, rightOption, chosen) })),
    result: resultOf(question, chosen),
    // An empty quote: the app found the word on no page.
    ...(quote === "" ? { source: null, quote: null } : { source: sourceOf(SAID, page), quote }),
  };
}

/** The question at this place of the list. Its kind follows from the list of the core server that holds it. */
export function shownOf(
  recorded: RecordedReadingSession | null,
  question: Question,
  chosen: number | undefined,
  book: BookOf,
): ShownQuestion {
  const questions = questionsOf(recorded);
  const place = questions.findIndex(({ id }) => id === question.id);
  const ofWords = recorded?.wordQuestions?.find(({ id }) => id === question.id);
  if (ofWords !== undefined) {
    return shownWordQuestion(ofWords, chosen, { place, count: questions.length }, book);
  }
  const isInferential = place >= (recorded?.questions?.length ?? 0);
  const { text, options, rightOption, quote, page } = question;
  return {
    number: String(place + 1),
    count: String(questions.length),
    text,
    hint: isInferential ? "inferentialHint" : null,
    options: options.map((option, at) => ({ text: option, mark: markOf(at, rightOption, chosen) })),
    result: resultOf(question, chosen),
    source: sourceOf(isInferential ? SHOWN : SAID, page),
    quote,
  };
}

const findingHeadings: ReadonlyMap<string, MessageKey> = new Map([
  ["misunderstanding", "findingMisunderstanding"],
  ["missing", "findingMissing"],
]);

export function findingOf({ kind, text, quote, page }: SummaryFinding): ShownFinding {
  return { heading: findingHeadings.get(kind) ?? null, text, source: sourceOf(SAID, page), quote };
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
    const questions = questionsOf(read.value.value);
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
    score: computed(() => scoreOf(read.value.value?.earned, locale.value)),
    question: computed(() => {
      const question = current.value;
      return question === null ? null : shownOf(read.value.value, question, chosen.value(question), ports);
    }),
    findings: computed(() => (read.value.value?.summaryFindings ?? []).map(findingOf)),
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
