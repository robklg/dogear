import { expect, test } from "vitest";

import { around, fill, followLocale, locale, localeFor, locales, messages } from ".";
import { en, type Messages } from "./en";

test("the first supported language a user prefers is the locale", () => {
  expect(localeFor(["fr-FR", "nl-NL", "en-GB"])).toBe("nl");
});

test.each(locales)("a user who prefers the language of the locale %s gets it", (code) => {
  expect(localeFor([`${code.toUpperCase()}-XX`])).toBe(code);
});

test("the locale is English when a user prefers no supported language", () => {
  expect(localeFor(["fr-FR"])).toBe("en");
});

test.each(locales)("SCORE-002 no text of the locale %s counts stars or points", (code) => {
  locale.value = code;

  const counting = Object.values(messages.value).filter((text) => /\b(stars?|points?|ster|sterren|punt|punten)\b/i.test(text));

  locale.value = "en";
  expect(counting).toEqual([]);
});

test("a placeholder is replaced by its value", () => {
  expect(fill("Your score: {score} out of 100.", { score: "70" })).toBe("Your score: 70 out of 100.");
});

test("a value is taken as it is, braces included", () => {
  expect(fill("Start reading {title}", { title: "{title} and {name}", name: "x" })).toBe(
    "Start reading {title} and {name}",
  );
});

test("a placeholder without a value stays", () => {
  expect(fill("Hello, {name}!", {})).toBe("Hello, {name}!");
});

test("the text around a placeholder is what stands before and after it", () => {
  expect(around("Your score: {score} out of 100.", "score")).toEqual({ before: "Your score: ", after: " out of 100." });
});

test("a text without the placeholder is all before it", () => {
  expect(around("Your score is on its way…", "score")).toEqual({ before: "Your score is on its way…", after: "" });
});

test.each(locales)("the catalog of the locale %s names the placeholders of the English one", (code) => {
  const placeholders = (catalog: Messages): [string, string[]][] =>
    Object.entries(catalog).map(([key, text]) => [key, (text.match(/\{\w+\}/g) ?? []).sort()]);
  locale.value = code;

  expect(Object.fromEntries(placeholders(messages.value))).toEqual(Object.fromEntries(placeholders(en)));
});

test("the language of the document follows the locale", () => {
  const root = { lang: "" };

  const stop = followLocale(root);
  expect(root.lang).toBe("en");

  locale.value = "nl";
  expect(root.lang).toBe("nl");

  stop();
  locale.value = "en";
  expect(root.lang).toBe("nl");
});
