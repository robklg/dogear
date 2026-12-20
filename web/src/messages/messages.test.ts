import { expect, test } from "vitest";

import { fill, followLocale, locale, localeFor } from ".";
import { en, type Messages } from "./en";
import { nl } from "./nl";

test("the first supported language a user prefers is the locale", () => {
  expect(localeFor(["fr-FR", "nl-NL", "en-GB"])).toBe("nl");
});

test("the locale is English when a user prefers no supported language", () => {
  expect(localeFor(["fr-FR"])).toBe("en");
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

test("the catalogs name the same placeholders", () => {
  const placeholders = (catalog: Messages): [string, string[]][] =>
    Object.entries(catalog).map(([key, text]) => [key, (text.match(/\{\w+\}/g) ?? []).sort()]);

  expect(Object.fromEntries(placeholders(nl))).toEqual(Object.fromEntries(placeholders(en)));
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
