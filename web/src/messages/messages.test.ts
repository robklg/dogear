import { expect, test } from "vitest";

import { localeFor } from ".";

test("the first supported language a user prefers is the locale", () => {
  expect(localeFor(["fr-FR", "nl-NL", "en-GB"])).toBe("nl");
});

test("the locale is English when a user prefers no supported language", () => {
  expect(localeFor(["fr-FR"])).toBe("en");
});
