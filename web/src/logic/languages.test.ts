import { expect, test } from "vitest";

import { knownLanguage } from "../mock/language";
import { everyLanguage, languageCodeOf, languageName } from "./languages";

test("a language code is a code of ISO 639-1, in lower case", () => {
  expect(languageCodeOf("nl")).toBe("nl");
  expect(languageCodeOf("NL")).toBe("nl");
  expect(languageCodeOf("xx")).toBeNull();
  expect(languageCodeOf("dut")).toBeNull();
  expect(languageCodeOf("")).toBeNull();
});

test("a language has the name that the browser gives it in the language of the app", () => {
  expect(languageName(knownLanguage("nl"), "en")).toBe("Dutch");
  expect(languageName(knownLanguage("nl"), "nl")).toBe("Nederlands");
});

test("every language is offered by name, sorted by name", () => {
  const codes: string[] = everyLanguage("en").map((language) => language.code);
  expect(codes).toContain("fy");
  const names = everyLanguage("en").map((language) => language.name);
  expect(names).toEqual([...names].sort((one, other) => one.localeCompare(other, "en")));
  expect(everyLanguage("en").find((language) => language.code === "fy")?.name).toBe("Western Frisian");
});
