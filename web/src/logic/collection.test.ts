import { signal } from "@preact/signals";
import { expect, test } from "vitest";

import { fakeScheduler, settled } from "../test/fakes";
import { createCollection } from "./collection";
import type { UnknownWord } from "./ports";

function word(id: string, over: Partial<UnknownWord>): UnknownWord {
  return { id, text: id, language: "en", bookId: "book", learned: false, ...over };
}

test("SCREEN-095 an explanation without a sentence of the book is a general one", async () => {
  const words = [
    word("sentence", { explanation: "A small bite.", quote: "One morsel was left." }),
    word("general", { explanation: "A lamp that one carries." }),
    word("unexplained", {}),
  ];
  const collection = createCollection({
    api: { listUnknownWords: async () => Promise.resolve({ kind: "confirmed", data: { words, total: 3, learned: 0 } }) },
    scheduler: fakeScheduler(),
    accountId: signal("account"),
    goals: signal(["vocabulary"]),
    shown: signal(true),
    maySend: signal(true),
    unanswered: signal(false),
    titleOf: () => null,
    locale: signal("en"),
    onNotSignedIn: () => expect.fail("signed out"),
  });
  await settled();

  expect(collection.shown.value?.words.map(({ isGeneral }) => isGeneral)).toEqual([false, true, false]);
});
