import { screen, waitFor } from "@testing-library/preact";
import { expect, test, vi } from "vitest";

import type { UnknownWord } from "../logic";
import { knownLanguage } from "../mock/language";
import { bookworm, device, enter, follow, fox, heading, press, said } from "../test/app";
import { settled } from "../test/fakes";
import { deviceOfWordReader, handIn, readToThePages, WORDS_TITLE, wordReader } from "../test/words";

const link = { name: "My words" };

function main(): string {
  return screen.getByRole("main").textContent;
}

function word(nth: number, over: Partial<UnknownWord> = {}): UnknownWord {
  return {
    id: `00000000-0000-4000-b000-${String(nth).padStart(12, "0")}`,
    text: `word${String(nth)}`,
    language: knownLanguage("en"),
    bookId: fox.id,
    learned: false,
    ...over,
  };
}

test("SCREEN-074 the app bar offers the collection to a reader with the goal vocabulary", async () => {
  await deviceOfWordReader();

  follow("My words");

  await heading("My words");
  await waitFor(() => {
    expect(main()).toContain("The words that you did not know come here.");
  });
  expect(screen.getByRole("link", link).getAttribute("aria-current")).toBe("page");
});

test("SCREEN-074 the app bar offers no collection without the goal, and none during a reading session", async () => {
  const without = await deviceOfWordReader({ ...bookworm, goals: ["comprehension"] });
  expect(screen.queryByRole("link", link)).toBeNull();
  without.close();

  const made = await deviceOfWordReader();
  await readToThePages(made);

  expect(screen.queryByRole("link", link)).toBeNull();
  press("Skip");
  await heading(WORDS_TITLE);
  expect(screen.queryByRole("link", link)).toBeNull();
});

test("SCREEN-074 no collection is offered during the onboarding", async () => {
  const account = { ...bookworm, goals: [] };
  const made = device([fox], account);
  made.server.holdSignIn(account);
  const app = await made.open();
  await waitFor(() => {
    expect(app.logic.view.screen.value).toBe("onboarding");
  });

  expect(screen.queryByRole("link", link)).toBeNull();
});

test("SCREEN-074 the statistics screen offers the collection to every account", async () => {
  const made = await deviceOfWordReader({ ...bookworm, goals: ["comprehension"] });
  vi.spyOn(made.server, "getStatistics").mockResolvedValue({
    kind: "confirmed",
    data: [
      {
        bookId: fox.id,
        day: "2026-01-01",
        language: knownLanguage("en"),
        startsBook: true,
        statistics: [{ key: "reading_minutes", value: 20 }],
      },
    ],
  });
  follow("Your progress");
  await heading("Your progress");
  await settled();

  follow("My words");

  await heading("My words");
});

test("SCREEN-074 a handed-in word shows with how far it is, also one without an explanation", async () => {
  const made = await deviceOfWordReader(wordReader);
  await readToThePages(made);
  press("Skip");
  await heading(WORDS_TITLE);
  enter("Type a word", "morsel");
  await handIn("Done");
  press("Done");
  await heading("Books");

  follow("My words");

  await waitFor(() => {
    expect(main()).toContain("0 of 1 learned");
  });
  expect(main()).toContain("morsel");
  expect(main()).toContain("This word has no explanation.");
  expect(main()).toContain(fox.title);
});

test("SCREEN-074 an explained and learned word shows its explanation and sentence, and more words follow", async () => {
  const made = await deviceOfWordReader();
  vi.spyOn(made.server, "listUnknownWords").mockImplementation(async (page) =>
    Promise.resolve({
      kind: "confirmed",
      data: {
        total: 2,
        learned: 1,
        words:
          page === 1
            ? [word(1, { learned: true, explanation: "A small bite.", quote: "One word1 was left." })]
            : [word(2)],
      },
    }),
  );
  follow("My words");
  await heading("My words");
  await waitFor(() => {
    expect(main()).toContain("A small bite.");
  });
  expect(main()).toContain("One word1 was left.");
  expect(main()).toContain("word1learned");

  press("Show more");

  await waitFor(() => {
    expect(main()).toContain("word2");
  });
  expect(screen.queryByRole("button", { name: "Show more" })).toBeNull();
});

test("SCREEN-074 SCREEN-095 only a general explanation says that it is one, and it has no sentence", async () => {
  const made = await deviceOfWordReader();
  vi.spyOn(made.server, "listUnknownWords").mockResolvedValue({
    kind: "confirmed",
    data: { total: 2, learned: 0, words: [word(1, { explanation: "A small bite." }), word(2)] },
  });
  follow("My words");
  await heading("My words");
  await waitFor(() => {
    expect(main()).toContain("A small bite.");
  });

  const line = "The app did not find this word on your pages. This is its general meaning.";
  const [first, second] = screen.getAllByRole("listitem").filter((item) => item.classList.contains("word"));
  expect(first?.textContent).toContain(`A small bite.${line}`);
  expect(second?.textContent).not.toContain(line);
  expect(screen.getByRole("main").querySelector("blockquote")).toBeNull();
});

test("SCREEN-074 without the core server the collection says so", async () => {
  const made = await deviceOfWordReader();
  vi.spyOn(made.server, "listUnknownWords").mockResolvedValue({ kind: "unreachable" });

  follow("My words");

  await heading("My words");
  await waitFor(() => {
    expect(said().statuses).toContain("You see your words when the app reaches the server again.");
  });
});
