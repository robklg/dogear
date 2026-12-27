import { expect, test } from "vitest";

import {
  addTyped,
  deselectWord,
  isUsableWord,
  LONGEST_WORD,
  MOST_WORDS_NAMED,
  selectWord,
  underlineWords,
  wordKey,
  type Choice,
} from "./unknown-words";

const none: Choice = { words: [], leftOut: [] };

function texts({ words }: Choice): readonly string[] {
  return words.map(({ text }) => text);
}

function named(...words: string[]): Choice {
  return words.reduce((choice, text) => addTyped(choice, text), none);
}

test("SCREEN-072 the bounds are those of the core server", () => {
  expect(MOST_WORDS_NAMED).toBe(5);
  expect(LONGEST_WORD).toBe(60);
});

test.each([
  ["a word", "crow", true],
  ["a few words", "in vain", true],
  ["the longest word", "a".repeat(60), true],
  ["a longer one", "a".repeat(61), false],
  ["nothing", "   ", false],
  ["marks only", "...", false],
  ["a number", "42", false],
])("SCREEN-072 %s can be named: %s", (_name, text, usable) => {
  expect(isUsableWord(text)).toBe(usable);
});

test.each([
  ["case", "Crow", "crow"],
  ["punctuation", "“crow!”", "crow"],
  ["a dash", "well—known", "well known"],
])("SCREEN-072 words that differ in %s are the same word", (_name, one, other) => {
  expect(wordKey(one)).toBe(wordKey(other));
});

test("SCREEN-072 another form of a word is another word", () => {
  expect(wordKey("crows")).not.toBe(wordKey("crow"));
});

test("SCREEN-072 the same word is held once, without the space around it", () => {
  expect(texts(named(" crow ", "Crow!", "fox"))).toEqual(["crow", "fox"]);
});

test("SCREEN-072 at most five words are selected", () => {
  const five = named("one", "two", "three", "four", "five");

  expect(texts(addTyped(five, "six"))).toEqual(["one", "two", "three", "four", "five"]);
});

test("DEVICE-019 a deselected word is kept apart, and selecting it takes it back", () => {
  const without = deselectWord(named("crow", "fox"), "crow");

  expect(texts(without)).toEqual(["fox"]);
  expect(without.leftOut).toEqual(["crow"]);
  const again = selectWord(without, { text: "crow", way: "typed" });
  expect(texts(again)).toEqual(["fox", "crow"]);
  expect(again.leftOut).toEqual([]);
});

test("SCREEN-072 underlined words are selected, apart from deselected ones and beyond five", () => {
  const held = underlineWords(deselectWord(named("crow", "beak"), "beak"), ["beak", "flattery", "Crow", "42"]);

  expect(held.words).toEqual([
    { text: "crow", way: "typed" },
    { text: "flattery", way: "underlined" },
  ]);
  const many = underlineWords(none, ["a", "b", "c", "d", "e", "f"]);
  expect(texts(many)).toEqual(["a", "b", "c", "d", "e"]);
});

test("SCREEN-072 underlined words that are held already change nothing", () => {
  const held = underlineWords(none, ["beak"]);

  expect(underlineWords(held, ["beak"])).toBe(held);
});
