import { screen, waitFor } from "@testing-library/preact";
import { expect, test, vi } from "vitest";

import { heading, press, type Device, type OpenApp } from "../test/app";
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
  expect(main()).not.toContain("beak means:");

  press(right);

  await waitFor(() => {
    expect(main()).toContain(`beak means: ${explanation}`);
  });
  expect(main()).not.toContain("You met this word before");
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
  expect(main()).not.toContain("before, in");
});
