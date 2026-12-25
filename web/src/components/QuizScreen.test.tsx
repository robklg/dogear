import { screen, waitFor } from "@testing-library/preact";
import { expect, test } from "vitest";

import { fakeUuid, pagePhoto, settled } from "../test/fakes";
import { deviceOfBookworm, enter, heading, press, said, type Device, type OpenApp } from "../test/app";

const minutes = 60_000;
const answerQuestions = "Answer the questions";

/** Read for twenty minutes, photograph a page and hand in a summary. */
async function handInWithPage(): Promise<Device & OpenApp> {
  const made = await deviceOfBookworm();
  press("Start reading The Fox and the Crow");
  await heading("You are reading");
  made.clock.advance(20 * minutes);
  press("Stop reading");
  await heading("Show your pages");
  made.logic.scanning.add(pagePhoto());
  await settled();
  press("Done");
  await heading("What did you read?");
  enter("Say in your own words what happened.", "A fox outwits a crow.");
  press("Hand in");
  await heading("Well done!");
  return made;
}

/** The questions are made, and the app asks until it has them. */
async function offered(made: Device & OpenApp): Promise<void> {
  await waitFor(() => {
    made.scheduler.runNext();
    expect(screen.getByRole("button", { name: answerQuestions })).toBeDefined();
  });
}

function main(): string {
  return screen.getByRole("main").textContent;
}

test("SCREEN-037 the questions are asked one at a time, and each answer shows the right one and its quote", async () => {
  await offered(await handInWithPage());

  press(answerQuestions);
  await heading("Questions");
  expect(main()).toContain("Question 1 of 3");
  expect(main()).not.toContain("The book says");
  press("The fox");

  await waitFor(() => {
    expect(said().statuses).toContain("Not quite. The right answer is: The crow");
  });
  expect(main()).toContain("The book says, on page 1:");
  expect(main()).toContain("A crow sat in a tree with a piece of cheese.");
  expect(main()).toContain("right answer");
  expect(main()).toContain("your answer");
  press("Next");
  await waitFor(() => {
    expect(main()).toContain("Question 2 of 3");
  });
  press("To sing");
  await waitFor(() => {
    expect(said().statuses).toContain("That's right!");
  });
  press("Next");
  await waitFor(() => {
    expect(main()).toContain("Question 3 of 3");
  });
  press("The cheese");
  press("Next");

  // Four stars for the time and one for two right answers of three.
  await waitFor(() => {
    expect(main()).toContain("You answered all the questions.");
    expect(said().statuses).toContain("You earned 50 points.");
  });
});

test("SCREEN-039 the book screen shows the score of the last reading session and offers its open questions", async () => {
  const made = await handInWithPage();
  await offered(made);
  press("Done");
  await heading("Books");

  press("Start reading The Fox and the Crow");
  await heading("Where you are");

  await waitFor(() => {
    expect(main()).toContain("You earned 40 points.");
  });
  press(answerQuestions);
  await heading("Questions");
  await waitFor(() => {
    expect(main()).toContain("Question 1 of 3");
  });
});

test("SCREEN-037 the questions of a book that the reader finished can still be answered", async () => {
  const made = await handInWithPage();
  await offered(made);
  press("I finished this book");
  press("Yes, I finished it");
  await settled();

  press(answerQuestions);
  await heading("Questions");

  await waitFor(() => {
    expect(main()).toContain("Question 1 of 3");
  });
  // Done on the last question leads back to the screen that the reader came from.
  for (const answer of ["The crow", "To sing", "The cheese"]) {
    press(answer);
    press("Next");
  }
  await settled();
  press("Done");
  expect(await heading("Well done!")).toBeDefined();
});

test("SCREEN-038 a reload of the questions without the core server says why there is none", async () => {
  const made = await handInWithPage();
  await offered(made);
  press(answerQuestions);
  await heading("Questions");
  made.close();
  made.server.goDown();

  await made.open();

  await heading("Questions");
  await waitFor(() => {
    expect(said().statuses).toContain("The app cannot reach its server. It keeps trying.");
  });
});

test("DEVICE-014 an answer without the core server is shown at once and sent when it is back", async () => {
  const made = await handInWithPage();
  await offered(made);
  press(answerQuestions);
  await heading("Questions");
  made.server.goDown();

  press("The crow");
  await waitFor(() => {
    expect(said().statuses).toContain("That's right!");
  });
  expect(made.logic.reading.answered.value).toHaveLength(1);
  made.server.comeUp();
  await made.logic.wake();
  await settled();

  expect(made.logic.reading.answered.value).toEqual([]);
  const recorded = await made.server.getReadingSession(fakeUuid(1));
  expect(recorded).toMatchObject({ data: { questions: [{ chosenOption: 0 }, {}, {}] } });
});
