// The figures of a book as the core server derives them, those of
// server/derived/src/dogear_derived/statistics.py (STAT-016, STAT-017).
import type { Statistic } from "../logic/ports";

const FEWEST_OF_A_FIGURE = 3;
const MOST_OF_A_USUAL_FIGURE = 10;
const WORDS_OF_A_RATE = 1000;

/** What one handed-in reading session tells for the figures. */
export interface ForFigures {
  readonly understanding: number | null;
  readonly speed: number | null;
  /** Null where the reader did not look for unknown words, or it has no words. */
  readonly unknownWords: number | null;
  readonly words: number;
}

function halfUp(numerator: number, denominator: number): number {
  return Math.floor((2 * numerator + denominator) / (2 * denominator));
}

function sumOf(numbers: readonly number[]): number {
  return numbers.reduce((sum, value) => sum + value, 0);
}

function mean(values: readonly number[]): number {
  return halfUp(sumOf(values), values.length);
}

function median(values: readonly number[]): number {
  const ordered = [...values].sort((one, other) => one - other);
  const half = Math.floor(ordered.length / 2);
  const middle = ordered.slice(ordered.length % 2 === 0 ? half - 1 : half, half + 1);
  return mean(middle);
}

interface Searched {
  readonly unknownWords: number;
  readonly words: number;
}

/** The unknown words per 1000 words read, in tenths, of all words together. */
function rate(searched: readonly Searched[]): number {
  const unknown = sumOf(searched.map((each) => each.unknownWords));
  return halfUp(unknown * WORDS_OF_A_RATE * 10, sumOf(searched.map((each) => each.words)));
}

function searchedOf({ unknownWords, words }: ForFigures): Searched | null {
  return unknownWords === null || words === 0 ? null : { unknownWords, words };
}

/** One figure over the reading sessions that have it, the last ones of them where a most is given. */
function figure<Value>(
  key: string,
  sessions: readonly ForFigures[],
  of: (session: ForFigures) => Value | null,
  derive: (values: readonly Value[]) => number,
  most: number,
): readonly Statistic[] {
  const values = sessions.flatMap((session) => of(session) ?? []).slice(-most) as Value[];
  return values.length < FEWEST_OF_A_FIGURE ? [] : [{ key, value: derive(values) }];
}

function figuresOver(sessions: readonly ForFigures[], most: number): Statistic[] {
  return [
    ...figure("understanding", sessions, (each) => each.understanding, mean, most),
    ...figure("reading_speed", sessions, (each) => each.speed, median, most),
    ...figure("unknown_words_rate", sessions, searchedOf, rate, most),
  ];
}

/** The figures of a book, over the reading sessions of its latest reading. */
export function figuresOf(sessions: readonly ForFigures[]): Statistic[] {
  return figuresOver(sessions, Number.MAX_SAFE_INTEGER);
}

/** The usual figures, over reading sessions of other books in the order of their starts. */
export function usualFiguresOf(sessions: readonly ForFigures[]): Statistic[] {
  return figuresOver(sessions, MOST_OF_A_USUAL_FIGURE);
}
