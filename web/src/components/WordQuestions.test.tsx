import { screen, waitFor } from "@testing-library/preact";
import { expect, test, vi } from "vitest";

import { locale } from "../messages";
import { enter, heading, press, type Device, type OpenApp } from "../test/app";
import { deviceOfWordReader, handIn, isPressed, readToTheWords } from "../test/words";

const answerQuestions = "Answer the questions";
const basicAnswers = ["The crow", "To sing", "The cheese"];
const question = "What does “beak” mean here?";
const sentence = "The crow knew the word “beak” well.";
const explanation = "Here “beak” means what the sentence tells about it.";
const right = "What “beak” says in this sentence";

function main(): string {
  return screen.getByRole("main").textContent;
}

/** Hand in with the underlined word "beak", and open the questions once they are made. */
async function openQuestions(made: Device & OpenApp): Promise<void> {
  await readToTheWords(made);
  await waitFor(() => {
    expect(isPressed("beak")).toBe(true);
  });
  await handIn("Done");
  await waitFor(() => {
    made.scheduler.runNext();
    expect(screen.getByRole("button", { name: answerQuestions })).toBeDefined();
  });
  press(answerQuestions);
  await heading("Questions");
}

/** Answer the basic questions, and stop at the first question about a word. */
async function toTheWordQuestion(answers: readonly string[] = basicAnswers): Promise<void> {
  for (const option of answers) {
    press(option);
    press("Next");
  }
  await waitFor(() => {
    expect(main()).toContain("What does");
  });
}

test("SCREEN-073 the sentence stands with the word question, and the explanation comes after the answer", async () => {
  const made = await deviceOfWordReader();
  await openQuestions(made);
  await toTheWordQuestion();
  expect(main()).toContain(question);
  expect(main()).toContain(sentence);
  expect(main()).not.toContain(explanation);
  expect(screen.queryByRole("term")).toBeNull();
  expect(screen.queryByRole("definition")).toBeNull();

  press(right);

  await waitFor(() => {
    expect(screen.getByRole("definition").textContent).toBe(explanation);
  });
  const term = screen.getByRole("term");
  expect(term.textContent).toBe("beak");
  // The word is in the language of the book, and the explanation in that of the app.
  expect(term.getAttribute("lang")).toBe("en");
  expect(screen.getByRole("definition").closest("main [lang]")).toBeNull();
  expect(main()).not.toContain("means:");
  expect(main()).not.toContain("You met this word before");
});

/** Answer for the core server with this explanation stored for each word. */
function storeExplanation(made: Device & OpenApp, stored: string): void {
  const answer = made.server.getReadingSession;
  vi.spyOn(made.server, "getReadingSession").mockImplementation(async (id) => {
    const read = await answer(id);
    return read.kind !== "confirmed" || read.data.wordQuestions === undefined
      ? read
      : {
          ...read,
          data: { ...read.data, wordQuestions: read.data.wordQuestions.map((asked) => ({ ...asked, explanation: stored })) },
        };
  });
}

test.each([
  ["en", "This means the hard mouth of a bird."],
  ["nl", "Dit betekent de harde mond van een vogel."],
] as const)("SCREEN-073 a stored explanation is shown unchanged, with the app in %s", async (language, stored) => {
  const made = await deviceOfWordReader();
  storeExplanation(made, stored);
  await openQuestions(made);
  await toTheWordQuestion();
  locale.value = language;

  press(right);

  await waitFor(() => {
    expect(screen.getByRole("definition").textContent).toBe(stored);
  });
  expect(screen.getByRole("term").textContent).toBe("beak");
  expect(main()).not.toMatch(/beak (means|betekent):/);
});

/** Read a day later, so the word of the first reading session is asked again. */
async function readAgain(made: Device & OpenApp): Promise<void> {
  await openQuestions(made);
  await toTheWordQuestion();
  press(right);
  press("Next");
  // From the questions back to the submitted reading session, and from there to the books.
  press("Done");
  await heading("Well done!");
  press("Done");
  await heading("Books");
  made.clock.advance(24 * 60 * 60_000);
  await readToTheWords(made);
  await waitFor(() => {
    expect(isPressed("beak")).toBe(true);
  });
  press("beak");
  await handIn("I knew every word");
  await waitFor(() => {
    made.scheduler.runNext();
    expect(screen.getByRole("button", { name: answerQuestions })).toBeDefined();
  });
  press(answerQuestions);
  await heading("Questions");
  // The stand-in gives the basic questions of every reading session the same identifiers, so this page takes them as
  // answered and opens at the word.
  await toTheWordQuestion([]);
}

test("SCREEN-073 a word of an earlier reading session names its book", async () => {
  const made = await deviceOfWordReader();

  await readAgain(made);

  expect(main()).toContain("You met this word before, in The Fox and the Crow.");
  expect(main()).not.toContain(explanation);
});

test("SCREEN-073 a word question without its word shows the right option and the sentence alone", async () => {
  const made = await deviceOfWordReader();
  // As the core server answers once the book of the word is deleted.
  const answer = made.server.getReadingSession;
  vi.spyOn(made.server, "getReadingSession").mockImplementation(async (id) => {
    const read = await answer(id);
    return read.kind !== "confirmed" || read.data.wordQuestions === undefined
      ? read
      : {
          ...read,
          data: {
            ...read.data,
            wordQuestions: read.data.wordQuestions.map((stored) => {
              const rest = { ...stored, askedAgain: true };
              delete rest.word;
              delete rest.explanation;
              delete rest.bookId;
              return rest;
            }),
          },
        };
  });
  await openQuestions(made);
  await toTheWordQuestion();

  press("Something to eat");

  await waitFor(() => {
    expect(main()).toContain("right answer");
  });
  expect(main()).toContain(sentence);
  expect(main()).toContain("You met this word before.");
  expect(main()).not.toContain("means:");
  expect(screen.queryByRole("term")).toBeNull();
  expect(main()).not.toContain("before, in");
});

const general = {
  en: "The app did not find this word on your pages. This is its general meaning.",
  nl: "De app vond dit woord niet op je bladzijden. Dit is de algemene betekenis.",
};
const lantern = "A lamp that you can carry";

/** Hand in with the typed word "lantern" alone, which no page holds, and stop at its question. */
async function toTheGeneralQuestion(made: Device & OpenApp): Promise<void> {
  await readToTheWords(made);
  await waitFor(() => {
    expect(isPressed("beak")).toBe(true);
  });
  press("beak");
  enter("Type a word", "lantern");
  await handIn("Done");
  await waitFor(() => {
    made.scheduler.runNext();
    expect(screen.getByRole("button", { name: answerQuestions })).toBeDefined();
  });
  press(answerQuestions);
  await heading("Questions");
  await toTheWordQuestion();
}

/** Whether the screen shows no sentence of the book and nothing that introduces one. */
function showsNoSentence(): void {
  expect(screen.getByRole("main").querySelector("blockquote")).toBeNull();
  expect(main()).not.toContain("The book says");
  expect(main()).not.toContain("on page");
}

test.each(["en", "nl"] as const)(
  "SCREEN-037 SCREEN-073 SCREEN-095 a word that no page holds has no sentence and says that its meaning is general, in %s",
  async (language) => {
    const made = await deviceOfWordReader();
    await toTheGeneralQuestion(made);
    expect(main()).toContain("What does “lantern” mean?");
    showsNoSentence();
    expect(main()).not.toContain(general.en);
    locale.value = language;

    press(lantern);

    await waitFor(() => {
      expect(screen.getByRole("term").textContent).toBe("lantern");
    });
    // The line stands below the explanation.
    expect(main()).toContain(`${screen.getByRole("definition").textContent}${general[language]}`);
    expect(screen.getByRole("button", { name: new RegExp(`^${lantern}`) }).textContent).toContain(
      language === "en" ? "right answer" : "goede antwoord",
    );
    showsNoSentence();
  },
);

test("SCREEN-095 a word of the passage is not told as a general one", async () => {
  const made = await deviceOfWordReader();
  await openQuestions(made);
  await toTheWordQuestion();

  press(right);

  await waitFor(() => {
    expect(screen.getByRole("definition")).toBeDefined();
  });
  expect(main()).not.toContain(general.en);
});
