import { screen, waitFor } from "@testing-library/preact";
import { expect, test, vi } from "vitest";

import { bookworm, enter, heading, press, said, valueOf } from "../test/app";
import { settled } from "../test/fakes";
import {
  chip,
  deviceOfWordReader,
  handIn,
  isPressed,
  photographAPage,
  readToThePages,
  readToTheWords,
  WORDS_TITLE,
} from "../test/words";

const field = "Type a word";
const hint = "Pick up to 5. After you hand in, the app explains the words that it finds on your pages.";
const hintWithoutPhoto =
  "Type up to 5. The app keeps them for you. It can explain a word only from a photo of your pages.";

function main(): string {
  return screen.getByRole("main").textContent;
}

function type(word: string): void {
  enter(field, word);
  press("Add");
}

test("SCREEN-072 the underlined word is selected, the hard words are offered, and the hand-in sends the choice", async () => {
  const made = await deviceOfWordReader();
  await readToTheWords(made);
  await waitFor(() => {
    expect(isPressed("beak")).toBe(true);
  });
  expect(main()).toContain("Words you underlined");
  expect(main()).toContain("Words that may be hard");
  expect(isPressed("flattery")).toBe(false);

  press("flattery");
  await handIn("Done");

  await waitFor(() => {
    expect(made.server.received.at(-1)?.kind).toBe("summary");
  });
  expect(made.server.received.at(-1)?.content).toMatchObject({
    unknownWords: [
      { text: "beak", way: "underlined" },
      { text: "flattery", way: "suggested" },
    ],
  });
});

test("SCREEN-072 an underlined word that was deselected stays so after a reload", async () => {
  const made = await deviceOfWordReader();
  await readToTheWords(made);
  await waitFor(() => {
    expect(isPressed("beak")).toBe(true);
  });
  press("beak");
  expect(isPressed("beak")).toBe(false);
  expect(screen.getByRole("button", { name: "I knew every word" })).toBeDefined();

  made.close();
  await made.open();
  await heading(WORDS_TITLE);
  await settled();

  await waitFor(() => {
    expect(isPressed("beak")).toBe(false);
  });
});

test("SCREEN-072 a typed word is selected, the field is empty again and keeps the focus", async () => {
  const made = await deviceOfWordReader();
  await readToTheWords(made);

  type("morsel");

  expect(isPressed("morsel")).toBe(true);
  expect(valueOf(field)).toBe("");
  expect(document.activeElement).toBe(screen.getByLabelText(field));
});

test("SCREEN-072 a typed word that is a chip selects that chip", async () => {
  const made = await deviceOfWordReader();
  await readToTheWords(made);
  await screen.findByRole("button", { name: "flattery" });

  type("Flattery");

  expect(screen.getAllByRole("button", { name: /flattery/i })).toHaveLength(1);
  expect(isPressed("flattery")).toBe(true);
});

test("SCREEN-072 a word that still stands in the field is taken along by the primary action", async () => {
  const made = await deviceOfWordReader();
  await readToThePages(made);
  press("Skip");
  await heading(WORDS_TITLE);
  expect(screen.getByRole("button", { name: "I knew every word" })).toBeDefined();

  enter(field, "morsel");
  await handIn("Done");

  await waitFor(() => {
    expect(made.server.received.at(-1)?.content).toMatchObject({ unknownWords: [{ text: "morsel", way: "typed" }] });
  });
});

test("SCREEN-072 the sixth word cannot be selected, and the screen says why", async () => {
  const made = await deviceOfWordReader();
  await readToTheWords(made);
  await screen.findByRole("button", { name: "flattery" });
  await waitFor(() => {
    expect(isPressed("beak")).toBe(true);
  });

  for (const word of ["one", "two", "three", "four"]) {
    type(word);
  }

  expect(chip("flattery").getAttribute("aria-disabled")).toBe("true");
  expect(said().statuses).toContain("5 words is enough for one time.");
  press("flattery");
  expect(isPressed("flattery")).toBe(false);
});

test("SCREEN-072 typing works while the suggestions are awaited, and nothing waits for them", async () => {
  const made = await deviceOfWordReader();
  vi.spyOn(made.server, "suggestWords").mockReturnValue(new Promise(() => undefined));
  await readToTheWords(made);
  await waitFor(() => {
    expect(said().statuses).toContain("Looking for hard words on your pages…");
  });

  type("morsel");
  await handIn("Done");
});

test("SCREEN-072 Back from the hand-in shows the words with the choice", async () => {
  const made = await deviceOfWordReader();
  await readToTheWords(made);
  type("morsel");
  press("Done");
  await heading("Ready to hand in?");

  press("Back");

  await heading(WORDS_TITLE);
  expect(isPressed("morsel")).toBe(true);
});

test("SCREEN-072 without the goal vocabulary the words are not asked", async () => {
  const made = await deviceOfWordReader({ ...bookworm, goals: ["comprehension"] });
  await readToThePages(made);

  press("Skip");

  await heading("What did you read?");
});

test("DEVICE-019 a tab that holds an older record keeps the words that another tab stored", async () => {
  const made = await deviceOfWordReader();
  await readToTheWords(made);
  await waitFor(() => {
    expect(isPressed("beak")).toBe(true);
  });
  made.close();
  const other = await made.open();

  for (const [tab, text] of [
    [made, "crow"],
    [other, "fox"],
  ] as const) {
    tab.logic.reading.changeWords(({ words, leftOut }) => ({ words: [...words, { text, way: "typed" }], leftOut }));
  }

  const shown = other.logic.reading.session.value;
  expect(shown.kind === "awaitingSummary" ? shown.words?.map(({ text }) => text) : []).toEqual(["beak", "crow", "fox"]);
});

test("SCAN-008 with the goal vocabulary the photos lead on to the words, also while a photo is read", async () => {
  const made = await deviceOfWordReader();
  vi.spyOn(made.server, "scanPages").mockReturnValue(new Promise(() => undefined));
  await readToThePages(made);
  await photographAPage(made);

  press("Done");

  await heading(WORDS_TITLE);
});

test("SCREEN-076 without a photo the screen promises no explanation, and asks for no suggestion", async () => {
  const made = await deviceOfWordReader();
  const suggest = vi.spyOn(made.server, "suggestWords");
  await readToThePages(made);
  press("Skip");
  await heading(WORDS_TITLE);
  await settled();

  expect(main()).toContain(hintWithoutPhoto);
  expect(suggest).not.toHaveBeenCalled();
});

test("SCREEN-072 typing works while the suggestions cannot be had", async () => {
  const made = await deviceOfWordReader();
  vi.spyOn(made.server, "suggestWords").mockResolvedValue({ kind: "unreachable" });
  await readToTheWords(made);

  type("morsel");

  expect(isPressed("morsel")).toBe(true);
  expect(screen.queryByRole("button", { name: "flattery" })).toBeNull();
});

test("SCREEN-076 after the only photo is removed the screen promises no explanation", async () => {
  const made = await deviceOfWordReader();
  await readToTheWords(made);
  press("Back");
  await heading("Show your pages");

  press("Photo 1: Page 12. 11 words.");
  press("Remove");
  await settled();
  press("Skip");
  await heading(WORDS_TITLE);

  await waitFor(() => {
    expect(main()).toContain(hintWithoutPhoto);
  });
});

test("SCREEN-076 with a photo the screen says that the words on the pages are explained", async () => {
  const made = await deviceOfWordReader();
  await readToTheWords(made);

  expect(main()).toContain(hint);
});

test("SCREEN-076 a photo that is not sent yet can still bring an explanation", async () => {
  const made = await deviceOfWordReader();
  vi.spyOn(made.server, "scanPages").mockResolvedValue({ kind: "unreachable" });
  await readToTheWords(made);

  expect(main()).toContain(hint);
});
