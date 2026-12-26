import { signal } from "@preact/signals";
import { expect, test } from "vitest";

import { en } from "../messages/en";
import { knownLanguage } from "../mock/language";
import { fakeCoreServer } from "../test/fakes";
import { createSettings, settingIds, settingQuestions } from "./settings";

test("SCREEN-050 the goals stand last in the list of settings", () => {
  expect(settingIds).toEqual(["appLanguage", "bookLanguages", "theme", "goals"]);
});

test("SCREEN-050 each setting has an editor and a question", () => {
  const settings = createSettings({
    api: fakeCoreServer([]),
    account: signal(null),
    accountId: () => null,
    fallback: signal(knownLanguage("en")),
    onConfirmed: () => undefined,
    onNotSignedIn: () => undefined,
  });

  for (const id of settingIds) {
    expect(settings[id].pending.value).toBe(false);
    expect(settings[id].failure.value).toBeNull();
    expect(en[settingQuestions[id]]).toContain("?");
  }
});
