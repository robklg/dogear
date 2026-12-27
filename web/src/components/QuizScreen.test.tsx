import { screen, waitFor } from "@testing-library/preact";
import { expect, test } from "vitest";

import { fakeUuid, pagePhoto, settled } from "../test/fakes";
import { deviceOfBookworm, enter, heading, openBook, press, said, startReading, type Device, type OpenApp } from "../test/app";

const minutes = 60_000;
const answerQuestions = "Answer the questions";
const basicAnswers = ["The crow", "To sing", "The cheese"];
// The right options of the inferential questions of the fake core server.
const inferentialAnswers = ["To get the cheese", "Proud"];
const hint = "Read between the lines: the book does not say it outright.";
const aboutSummary = "About your summary";

function answer(options: readonly string[]): void {
  for (const option of options) {
    press(option);
    press("Next");
  }
}

/** Read for twenty minutes, photograph a page and hand in a summary. */
async function handInWithPage(): Promise<Device & OpenApp> {
  const made = await deviceOfBookworm();
  await startReading();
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
  expect(main()).toContain("Question 1 of 5");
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
    expect(main()).toContain("Question 2 of 5");
  });
  press("To sing");
  await waitFor(() => {
    expect(said().statuses).toContain("That's right!");
  });
  press("Next");
  await waitFor(() => {
    expect(main()).toContain("Question 3 of 5");
  });
  press("The cheese");
  press("Next");
  for (const answer of inferentialAnswers) {
    press(answer);
    press("Next");
  }

  // 40 for the time, 15 for the summary, 5 for the inferential questions and 4 for the right answers.
  await waitFor(() => {
    expect(main()).toContain("You answered all the questions.");
    expect(said().statuses).toContain("You earned 64 dog-ears.");
  });
  expect(main()).toContain("questions between the lines5right answers4");
});

test("SCREEN-039 the book screen shows the score of the last reading session and offers its open questions", async () => {
  const made = await handInWithPage();
  await offered(made);
  press("Done");
  await heading("Books");

  await openBook();

  await waitFor(() => {
    expect(main()).toContain("You earned 55 dog-ears.");
  });
  press(answerQuestions);
  await heading("Questions");
  await waitFor(() => {
    expect(main()).toContain("Question 1 of 5");
  });
});

test("SCREEN-037 the questions of a book that the reader finished can still be answered", async () => {
  const made = await handInWithPage();
  await offered(made);
  press("I finished this book");
  press("Yes, I finished it");
  await heading("Great, you finished the book!");
  press("Done");
  await heading("Well done!");
  await settled();

  press(answerQuestions);
  await heading("Questions");

  await waitFor(() => {
    expect(main()).toContain("Question 1 of 5");
  });
  // Done on the last question leads back to the screen that the reader came from.
  for (const answer of [...basicAnswers, ...inferentialAnswers]) {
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

/** The questions of the screen, with the basic ones answered. */
async function atInferential(): Promise<Device & OpenApp> {
  const made = await handInWithPage();
  await offered(made);
  press(answerQuestions);
  await heading("Questions");
  answer(basicAnswers);
  await waitFor(() => {
    expect(main()).toContain("Question 4 of 5");
  });
  await settled();
  return made;
}

test("SCREEN-057 an inferential question says that the book does not state its answer", async () => {
  const made = await handInWithPage();
  await offered(made);
  press(answerQuestions);
  await heading("Questions");
  expect(main()).not.toContain(hint);
  answer(basicAnswers);

  await waitFor(() => {
    expect(main()).toContain("Question 4 of 5");
  });
  expect(main()).toContain(hint);
  expect(main()).not.toContain("This tells you");
  press("To get the cheese");

  await waitFor(() => {
    expect(said().statuses).toContain("That's right!");
  });
  expect(main()).toContain("This tells you, on page 2:");
  expect(main()).not.toContain("The book says");
  expect(main()).toContain(hint);
});

test("SCREEN-056 the findings show at the end of the questions and with the summary, and not before", async () => {
  await atInferential();
  answer(inferentialAnswers.slice(0, 1));
  await settled();
  expect(main()).not.toContain(aboutSummary);
  press("Proud");
  await settled();
  expect(main()).not.toContain(aboutSummary);
  press("Next");

  await waitFor(() => {
    expect(main()).toContain(aboutSummary);
  });
  for (const text of ["This went differently:", "You could add:", "The book says, on page 3:", "The cheese fell to the ground."]) {
    expect(main()).toContain(text);
  }
  press("Done");

  await heading("Well done!");
  await waitFor(() => {
    expect(main()).toContain(aboutSummary);
  });
});

test("SCREEN-056 DEVICE-014 the findings follow once the last answer, given without a connection, is sent", async () => {
  const made = await atInferential();
  answer(inferentialAnswers.slice(0, 1));
  await settled();
  made.server.goDown();

  answer(inferentialAnswers.slice(1));

  await waitFor(() => {
    expect(main()).toContain("You answered all the questions.");
  });
  expect(made.logic.reading.answered.value).toHaveLength(1);
  expect(main()).not.toContain(aboutSummary);
  made.server.comeUp();
  await made.logic.wake();

  await waitFor(() => {
    expect(main()).toContain(aboutSummary);
  });
  press("Done");
  await heading("Well done!");
  expect(main()).toContain(aboutSummary);
});
