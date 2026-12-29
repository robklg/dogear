// The unknown words as the stand-ins for the core server hold them: the words of a hand-in, the word questions
// of an assessment, the collection and the learned words of server/derived. The stand-ins explain every named
// word with an invented sentence, as the fixed LLM provider of a local assessment worker does, and one word in
// general, as for a word that the passage does not hold.
import type {
  NamedWord,
  ReadingSession,
  UnknownWord,
  UnknownWordPage,
  WordQuestion,
} from "../api/generated/client.schemas";
import { isUsableWord, MOST_WORDS_NAMED, wordKey } from "../logic/unknown-words";

/** The underlined and the hard words that every page shows. */
export const UNDERLINED: readonly string[] = ["beak"];
export const HARD: readonly string[] = ["flattery", "perched"];
/** A word that a reader can name and that no page holds. */
const NO_PAGE_HOLDS = "lantern";

// The numbers of server/domain/src/dogear_domain/words.py.
const MOST_ASKED_AGAIN = 3;
const DAYS_BEFORE_ASKED_AGAIN = 1;
const WORDS_A_PAGE = 100;

/** A handed-in reading session with what it tells of its words. */
export interface WithWords {
  readonly readingSession: ReadingSession;
  /** The language of its book. */
  readonly language: string;
  readonly day: string;
  /** The words of its hand-in. Missing where the reader was not asked. */
  readonly named?: readonly NamedWord[] | undefined;
  readonly questions?: readonly WordQuestion[] | undefined;
}

/** The first five different words of a hand-in that can be words (WORD-002). */
export function keptWords(given: readonly NamedWord[]): NamedWord[] {
  const byKey = new Map<string, NamedWord>();
  for (const { text, way } of given) {
    const key = wordKey(text);
    if (isUsableWord(text) && !byKey.has(key)) {
      byKey.set(key, { text: text.trim(), way });
    }
  }
  return [...byKey.values()].slice(0, MOST_WORDS_NAMED);
}

function sameWord(one: string, language: string, other: string, otherLanguage: string): boolean {
  return language === otherLanguage && wordKey(one) === wordKey(other);
}

/** The place of the first reading session in which the word, asked again, was answered right, or -1. */
function learnedIn(sessions: readonly WithWords[], text: string, language: string, from = 0): number {
  return sessions.findIndex(
    (session, place) =>
      place >= from &&
      (session.questions ?? []).some(
        (question) =>
          question.askedAgain &&
          question.word !== undefined &&
          question.chosenOption === question.rightOption &&
          sameWord(question.word, session.language, text, language),
      ),
  );
}

/** The question about "lantern", the one word that no page holds: a general one, without a sentence. */
function generalQuestionOf(id: string, word: string, bookId: string): WordQuestion {
  return {
    id,
    text: `What does “${word}” mean?`,
    options: ["A lamp that you can carry", "Something to eat", "A kind of bird"],
    rightOption: 0,
    quote: "",
    askedAgain: false,
    word,
    explanation: `A ${word} is a lamp that you can carry, with glass around its light.`,
    bookId,
  };
}

/** A question about a word, with the sentence that holds it. */
function questionOf(id: string, word: string, bookId: string): WordQuestion {
  if (wordKey(word) === NO_PAGE_HOLDS) {
    return generalQuestionOf(id, word, bookId);
  }
  return {
    id,
    text: `What does “${word}” mean here?`,
    options: [`What “${word}” says in this sentence`, "Something to eat", "A kind of bird"],
    rightOption: 0,
    quote: `The crow knew the word “${word}” well.`,
    page: 1,
    askedAgain: false,
    word,
    explanation: `Here “${word}” means what the sentence tells about it.`,
    bookId,
  };
}

function daysAfter(day: string, days: number): string {
  const date = new Date(`${day}T00:00:00.000Z`);
  date.setUTCDate(date.getUTCDate() + days);
  return date.toISOString().slice(0, 10);
}

/** The stored question of each word to ask again, the longest ago first (WORD-004). */
function toAskAgain(earlier: readonly WithWords[], language: string, day: string): readonly WordQuestion[] {
  const due = new Map<string, { readonly question: WordQuestion; readonly last: string }>();
  earlier.forEach((session, place) => {
    if (session.language !== language) {
      return;
    }
    for (const { text } of session.named ?? []) {
      const question = session.questions?.find((other) => other.word === text && !other.askedAgain);
      const isLearned = learnedIn(earlier, text, language, place + 1) !== -1;
      if (question === undefined || isLearned) {
        due.delete(wordKey(text));
        continue;
      }
      due.set(wordKey(text), { question, last: session.day });
    }
    for (const { word } of session.questions?.filter((question) => question.askedAgain) ?? []) {
      const held = word === undefined ? undefined : due.get(wordKey(word));
      if (word !== undefined && held !== undefined) {
        due.set(wordKey(word), { question: held.question, last: session.day });
      }
    }
  });
  return [...due.values()]
    .filter(({ last }) => daysAfter(last, DAYS_BEFORE_ASKED_AGAIN) <= day)
    .sort((one, other) => one.last.localeCompare(other.last))
    .slice(0, MOST_ASKED_AGAIN)
    .map(({ question }) => question);
}

/**
 * The word questions of an assessment: those of its own words, then those of earlier reading sessions, which are
 * asked only where the hand-in told that the reader looked for words (WORD-011). `newId` gives each its
 * identifier.
 */
export function wordQuestionsOf(
  session: WithWords,
  earlier: readonly WithWords[],
  newId: (nth: number) => string,
): WordQuestion[] {
  if (session.named === undefined) {
    return [];
  }
  const { bookId } = session.readingSession;
  const own = session.named.map(({ text }, nth) => questionOf(newId(nth), text, bookId));
  const again = toAskAgain(earlier, session.language, session.day)
    .filter(({ word = "" }) => !session.named?.some(({ text }) => wordKey(text) === wordKey(word)))
    .map((stored, nth) => {
      const question = { ...stored, id: newId(own.length + nth), askedAgain: true };
      delete question.chosenOption;
      return question;
    });
  return [...own, ...again];
}

/**
 * How many of the words named in these reading sessions are learned, also later, each word once (SES-016).
 * `all` are the handed-in reading sessions of the account, oldest first.
 */
export function learnedOf(all: readonly WithWords[], counted: ReadonlySet<string>): number {
  const found = new Set<string>();
  for (const { readingSession, language, named = [] } of all) {
    for (const { text } of named) {
      if (counted.has(readingSession.id) && learnedIn(all, text, language) !== -1) {
        found.add(`${language} ${wordKey(text)}`);
      }
    }
  }
  return found.size;
}

/** The number of learned words of its language up to and including each reading session (STAT-009). */
export function learnedUpTo(sessions: readonly WithWords[]): readonly number[] {
  const learned = new Map<string, Set<string>>();
  return sessions.map(({ language, questions = [] }) => {
    const words = learned.get(language) ?? new Set<string>();
    learned.set(language, words);
    for (const { askedAgain, word, chosenOption, rightOption } of questions) {
      if (askedAgain && word !== undefined && chosenOption === rightOption) {
        words.add(wordKey(word));
      }
    }
    return words.size;
  });
}

/** What a word of the collection tells of its explanation, and the book of it. */
type Explained = Pick<UnknownWord, "bookId" | "explanation" | "quote" | "page">;

/** The explanation of a word after it was named again: the newest of a sentence, else the newest (WORD-008). */
function explainedAs(bookId: string, question: WordQuestion | undefined, before: UnknownWord | undefined): Explained {
  const isGeneral = question?.quote === "";
  if (question?.explanation !== undefined && (!isGeneral || before?.quote === undefined)) {
    const { explanation, quote } = question;
    return { bookId, explanation, ...(isGeneral ? {} : { quote, page: 1 }) };
  }
  if (before?.explanation === undefined) {
    return { bookId };
  }
  const { explanation, quote, page } = before;
  const sentence = quote === undefined || page === undefined ? {} : { quote, page };
  return { bookId: before.bookId, explanation, ...sentence };
}

/** The identifier of the word named at this place of the reading session at this place. */
function wordId(place: number, nth: number): string {
  return `00000000-0000-4000-b000-${String(place * MOST_WORDS_NAMED + nth).padStart(12, "0")}`;
}

/**
 * The words named in one of the reading sessions, each with the explanation of that reading session, or undefined
 * where its reader was not asked (SES-021). The sessions come oldest first.
 */
export function wordsOfSession(sessions: readonly WithWords[], readingSessionId: string): UnknownWord[] | undefined {
  const place = sessions.findIndex(({ readingSession }) => readingSession.id === readingSessionId);
  const session = sessions[place];
  return session?.named?.map(({ text }, nth) => ({
    id: wordId(place, nth),
    text,
    language: session.language,
    learned: learnedIn(sessions, text, session.language) !== -1,
    ...explainedAs(
      session.readingSession.bookId,
      session.questions?.find((other) => other.word === text && !other.askedAgain),
      undefined,
    ),
  }));
}

/** One page of the words, each once, the one named last first (WORD-008). The sessions come oldest first. */
export function collectionOf(sessions: readonly WithWords[], page: number): UnknownWordPage {
  const words = new Map<string, UnknownWord>();
  sessions.forEach((session, place) => {
    for (const [nth, { text }] of (session.named ?? []).entries()) {
      const key = `${session.language} ${wordKey(text)}`;
      const question = session.questions?.find((other) => other.word === text && !other.askedAgain);
      const before = words.get(key);
      words.delete(key);
      words.set(key, {
        id: wordId(place, nth),
        text,
        language: session.language,
        learned: learnedIn(sessions, text, session.language) !== -1,
        ...explainedAs(session.readingSession.bookId, question, before),
      });
    }
  });
  const all = [...words.values()].reverse();
  return {
    words: all.slice((page - 1) * WORDS_A_PAGE, page * WORDS_A_PAGE),
    total: all.length,
    learned: all.filter(({ learned }) => learned).length,
  };
}
