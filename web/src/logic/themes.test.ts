import { expect, test } from "vitest";

import { messages, locale, locales } from "../messages";
import { freeThemes, isTheme, themes } from "./themes";

test.each(locales)("SCREEN-083 every theme has a name in the locale %s", (code) => {
  locale.value = code;
  const names = themes.map(({ label }) => messages.value[label]);
  locale.value = "en";

  expect(names).toHaveLength(8);
  expect(new Set(names).size).toBe(8);
  expect(names.every((name) => name !== "")).toBe(true);
});

test("SCREEN-055 light and dark belong to every account, and a theme that the app does not know is none", () => {
  expect(freeThemes).toEqual(["light", "dark"]);
  expect(themes.every(({ value }) => isTheme(value))).toBe(true);
  expect(isTheme("sepia")).toBe(false);
});
