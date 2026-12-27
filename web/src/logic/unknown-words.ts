// The unknown words that a reader names before the hand-in: the bounds, and what
// selecting, deselecting and typing a word make of the choice. The core server
// decides on the words (WORD-002). The app counts as it does.
import type { NamedWord } from "./ports";

export const MOST_WORDS_NAMED = 5;
export const LONGEST_WORD = 60;

/** What the device holds of the choice of a reader. */
export interface Choice {
  /** The selected words, in the order in which they were selected. */
  readonly words: readonly NamedWord[];
  /** The words that the reader deselected. */
  readonly leftOut: readonly string[];
}

const DASH = /[\u2013\u2014]/g;
const NOT_IN_A_WORD = /[^\p{L}\p{N}]/gu;

/** Two texts with the same key are the same word: the letters count, and case and punctuation do not. */
export function wordKey(text: string): string {
  return text
    .normalize("NFC")
    .replace(DASH, " ")
    .split(/\s+/)
    .map((run) => run.toLowerCase().replace(NOT_IN_A_WORD, ""))
    .filter((run) => run !== "")
    .join(" ");
}

export function isUsableWord(text: string): boolean {
  const trimmed = text.trim();
  return /\p{L}/u.test(trimmed) && Array.from(trimmed).length <= LONGEST_WORD;
}

function isSameWord(one: string, other: string): boolean {
  return wordKey(one) === wordKey(other);
}

export function isSelected({ words }: Choice, text: string): boolean {
  return words.some((word) => isSameWord(word.text, text));
}

export function isFull({ words }: Choice): boolean {
  return words.length >= MOST_WORDS_NAMED;
}

/** The choice with this word. It stays as it is where the word is selected, is no word or five are. */
export function selectWord(choice: Choice, { text, way }: NamedWord): Choice {
  if (isSelected(choice, text) || isFull(choice) || !isUsableWord(text)) {
    return choice;
  }
  return {
    words: [...choice.words, { text: text.trim(), way }],
    leftOut: choice.leftOut.filter((other) => !isSameWord(other, text)),
  };
}

export function deselectWord(choice: Choice, text: string): Choice {
  const word = choice.words.find((other) => isSameWord(other.text, text));
  return word === undefined
    ? choice
    : { words: choice.words.filter((other) => other !== word), leftOut: [...choice.leftOut, word.text] };
}

/** The choice with a typed word. A word that a chip offers is selected as that chip. */
export function addTyped(choice: Choice, text: string, offered: readonly NamedWord[] = []): Choice {
  return selectWord(choice, offered.find((word) => isSameWord(word.text, text)) ?? { text, way: "typed" });
}

/** Underlined words are selected when they arrive, apart from those that the reader deselected. */
export function underlineWords(choice: Choice, underlined: readonly string[]): Choice {
  return underlined.reduce(
    (held, text) =>
      held.leftOut.some((other) => isSameWord(other, text)) ? held : selectWord(held, { text, way: "underlined" }),
    choice,
  );
}
