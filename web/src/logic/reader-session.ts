// One handed-in reading session of the chosen reader, as a parent sees it (SCREEN-105). It is asked for only while its
// screen shows, the device keeps nothing of it, and nothing on the screen changes it.
import { computed, type ReadonlySignal, type Signal } from "@preact/signals";

import { locale, type MessageKey } from "../messages";
import type { ChosenReaderSession } from "./chosen-reader-session";
import { clockTime, MINUTE } from "./format";
import type { Line } from "./progress";
import type { Covers, HouseholdReadingApi, Question, ReadingSessionInFull, UnknownWord } from "./ports";
import { findingOf, questionsOf, shownOf, type BookOf, type ShownFinding, type ShownQuestion } from "./quiz";
import { createReaderRead, type ReaderReadPorts } from "./reader-overview";
import { scoreOf, type ShownScore } from "./score";
import { readerSessionStatistics, statisticsOf, type ShownStatistic } from "./statistics";
import { intervalsOf, timerOf } from "./timer";
import type { UnknownSession } from "./view";
import { wordingAbout } from "./wording";
import { weekdayOfDay } from "./year";

export interface ShownSessionOption {
  readonly text: string;
  readonly right: boolean;
  /** The reader chose it. */
  readonly chosen: boolean;
}

export interface ShownSessionQuestion extends Pick<
  ShownQuestion,
  "number" | "count" | "text" | "source" | "quote" | "aboutWord"
> {
  readonly id: string;
  readonly hint: Line | null;
  readonly options: readonly ShownSessionOption[];
  /** Whether the answer is right, or that there is none. */
  readonly result: Line;
}

export interface ShownSessionWord {
  readonly id: string;
  readonly text: string;
  readonly language: string;
  readonly explanation: string | null;
  /** The explanation tells the usual meaning of a word that the app found on no page. */
  readonly isGeneral: boolean;
  /** What stands in place of a missing explanation, or null. */
  readonly unexplained: MessageKey | null;
}

export interface ShownReaderSession {
  readonly book: { readonly title: string; readonly author: string | null; readonly cover: string | null };
  /** The day in words. */
  readonly day: string;
  /** The time of its start. */
  readonly start: string;
  /** The reading time. */
  readonly time: readonly ShownStatistic[];
  readonly score: ShownScore | null;
  readonly summary: string | null;
  readonly findings: readonly ShownFinding[];
  /** There is a summary, and a question still lacks its answer, so the findings are not told yet. */
  readonly findingsAwaited: boolean;
  readonly questions: readonly ShownSessionQuestion[];
  /** What stands in place of the questions, or null. */
  readonly noQuestions: MessageKey | null;
  /** Null where the reader was not asked for words. */
  readonly words: readonly ShownSessionWord[] | null;
}

interface Looking {
  /** The date of the device. */
  readonly today: string;
  readonly locale: string;
  readonly coverOf: (bookId: string) => string;
}

// None of the messages about a reading session names the reader.
const about = wordingAbout("");

function keyAbout(message: MessageKey): MessageKey {
  return about({ message, values: {} }).message;
}

function bookShown({ book }: ReadingSessionInFull, coverOf: Looking["coverOf"]): ShownReaderSession["book"] {
  return { title: book.title, author: book.author ?? null, cover: book.hasCover ? coverOf(book.id) : null };
}

/** The minutes that count, and while they are not told those of the timer, as in the row of the day. */
function minutesOf({ readingTime, intervals, startedAt, stoppedAt }: ReadingSessionInFull): number {
  const timed = intervals ?? intervalsOf({ startedAt, stoppedAt: stoppedAt ?? null });
  return readingTime?.minutes ?? Math.floor(timerOf(timed) / MINUTE);
}

function scoreShown({ earned }: ReadingSessionInFull, shownIn: string): ShownScore | null {
  const score = scoreOf(earned, shownIn);
  if (score === null) {
    return null;
  }
  const note = score.note === null ? null : keyAbout(score.note);
  return { ...score, line: about(score.line), note };
}

function findingsShown({ summaryFindings = [] }: ReadingSessionInFull): readonly ShownFinding[] {
  return summaryFindings.map(findingOf).map(({ heading, source, ...finding }) => ({
    ...finding,
    heading: heading === null ? null : keyAbout(heading),
    source: about(source),
  }));
}

/** A word of an earlier reading session is told with its book only where that is the book of this one. */
function bookOfSession({ book }: ReadingSessionInFull): BookOf {
  return {
    titleOf: (bookId) => (bookId === book.id ? book.title : null),
    languageOf: (bookId) => (bookId === book.id ? book.language : null),
  };
}

function hintOf({ hint, hintValues = {} }: ShownQuestion): Line | null {
  return hint === null ? null : about({ message: hint, values: hintValues });
}

/**
 * What a question about a word tells of it. The explanation of a word of this reading session stands with the unknown
 * words, not at its question.
 */
function aboutWordOf(
  { wordQuestions = [] }: ReadingSessionInFull,
  { id }: Question,
  { aboutWord }: ShownQuestion,
): Pick<ShownQuestion, "aboutWord"> {
  if (aboutWord === undefined) {
    return {};
  }
  const isOwn = wordQuestions.some((question) => question.id === id && !question.askedAgain);
  return { aboutWord: isOwn ? { ...aboutWord, meaning: null } : aboutWord };
}

function questionShown(answer: ReadingSessionInFull, question: Question): ShownSessionQuestion {
  const { id, options, rightOption, chosenOption } = question;
  const shown = shownOf(answer, question, chosenOption, bookOfSession(answer));
  const { number, count, text, source, quote, result } = shown;
  return {
    id,
    number,
    count,
    text,
    hint: hintOf(shown),
    options: options.map((option, at) => ({ text: option, right: at === rightOption, chosen: at === chosenOption })),
    result: result === null ? { message: "readerAnswerNone", values: {} } : about(result),
    source: source === null ? null : about(source),
    quote,
    ...aboutWordOf(answer, question, shown),
  };
}

function noQuestionsOf(answer: ReadingSessionInFull): MessageKey | null {
  if (questionsOf(answer).length > 0) {
    return null;
  }
  return answer.questionsAwaited === true ? "readerQuestionsAwaited" : "readerQuestionsNone";
}

/**
 * A missing explanation is made with the questions, so while those are awaited nothing is said of it: the line about
 * the questions tells that something is still to come.
 */
function wordShown(
  { id, text, language, explanation, quote }: UnknownWord,
  isAwaited: boolean,
): ShownSessionWord {
  const isMissing = explanation === undefined;
  return {
    id,
    text,
    language,
    explanation: explanation ?? null,
    isGeneral: !isMissing && quote === undefined,
    unexplained: isMissing && !isAwaited ? "readerWordUnexplained" : null,
  };
}

function wordsShown({ unknownWords, questionsAwaited }: ReadingSessionInFull): ShownReaderSession["words"] {
  return unknownWords?.map((word) => wordShown(word, questionsAwaited === true)) ?? null;
}

/** One reading session of a reader as it shows. */
export function shownReaderSession(answer: ReadingSessionInFull, looking: Looking): ShownReaderSession {
  const summary = answer.summary?.text ?? null;
  const questions = questionsOf(answer);
  return {
    book: bookShown(answer, looking.coverOf),
    day: weekdayOfDay(answer.day, looking.today, looking.locale),
    start: clockTime(answer.startedAt, looking.locale),
    time: statisticsOf(
      [{ key: "reading_minutes", value: minutesOf(answer) }],
      readerSessionStatistics,
      looking.locale,
    ),
    score: scoreShown(answer, looking.locale),
    summary,
    findings: findingsShown(answer),
    findingsAwaited: summary !== null && questions.some(({ chosenOption }) => chosenOption === undefined),
    questions: questions.map((question) => questionShown(answer, question)),
    noQuestions: noQuestionsOf(answer),
    words: wordsShown(answer),
  };
}

/** The routes that show the screen of a reading session. */
export type SessionRoute = "readerSession" | "readerBookSession";

// The functions are properties, so a component can pass one on as a handler.
export interface ReaderSession {
  /** Null while there is no answer. */
  readonly shown: ReadonlySignal<ShownReaderSession | null>;
  /** What to say in its place, or null. */
  readonly notice: ReadonlySignal<MessageKey | null>;
  /** Show this reading session of the chosen reader. */
  readonly choose: (readingSessionId: string, route: SessionRoute) => void;
  readonly wake: () => Promise<void>;
}

export interface ReaderSessionPorts extends ReaderReadPorts {
  readonly api: Pick<HouseholdReadingApi, "getReadingSessionOfReader">;
  readonly covers: Pick<Covers, "ofBook">;
  readonly chosen: ChosenReaderSession;
  /** The chosen reading session that the core server answered as unknown, which the view reads. */
  readonly unknownSession: Signal<UnknownSession | null>;
  readonly open: (route: SessionRoute) => void;
}

/**
 * The chosen reading session of the chosen reader, or null. One that the core server answered as unknown is none, so
 * the read forgets the refusal and asks again once it is chosen again.
 */
function partOf({ chosen, readerId, unknownSession }: ReaderSessionPorts): ReadonlySignal<string | null> {
  return computed(() => {
    const held = chosen.held.value;
    if (held?.readerId !== readerId.value) {
      return null;
    }
    const unknown = unknownSession.value;
    const isUnknown = unknown?.readerId === held.readerId && unknown.readingSessionId === held.readingSessionId;
    return isUnknown ? null : held.readingSessionId;
  });
}

export function createReaderSession(ports: ReaderSessionPorts): ReaderSession {
  const read = createReaderRead<ReadingSessionInFull>(
    ports,
    async (readerId, readingSessionId) => {
      const answer = await ports.api.getReadingSessionOfReader(readerId, readingSessionId);
      if (answer.kind === "rejected" && answer.code === "reading_session_unknown") {
        ports.unknownSession.value = { readerId, readingSessionId };
      }
      return answer;
    },
    partOf(ports),
  );
  const shown = computed(() => {
    const answer = read.value.value;
    return answer === null
      ? null
      : shownReaderSession(answer, { today: read.today.value, locale: locale.value, coverOf: ports.covers.ofBook });
  });
  return {
    shown,
    notice: computed(() => (shown.value === null ? read.pending.value : null)),
    choose: (readingSessionId, route) => {
      const readerId = ports.readerId.peek();
      if (readerId !== null) {
        ports.unknownSession.value = null;
        ports.chosen.choose(readerId, readingSessionId);
        ports.open(route);
      }
    },
    wake: read.wake,
  };
}
