// The skip of a summary and the way back to it, as a reader of the tier explorer sees them.
import { screen, waitFor } from "@testing-library/preact";
import { expect, test } from "vitest";

import type { Account } from "../logic";
import { pagePhoto, settled } from "../test/fakes";
import {
  bookworm,
  device,
  enter,
  heading,
  openBook,
  press,
  startReading,
  stopReading,
  valueOf,
  type Device,
  type OpenApp,
} from "../test/app";

const explorer: Account = { ...bookworm, tier: "explorer" };
const summaryLabel = "Say in your own words what happened.";
const skipAction = "Skip the summary";
const cost = "If you skip it, you earn no dog-ears for a summary.";
const hint = "You can still write the summary until you answer a question.";
const write = "Write a summary";
const answerQuestions = "Answer the questions";

async function deviceAfterReading(account: Account = explorer): Promise<Device & OpenApp> {
  const made = device(undefined, account);
  made.server.holdSignIn(account);
  const app = await made.open();
  await screen.findByRole("button", { name: "Open The Fox and the Crow" });
  await startReading();
  made.clock.advance(20 * 60_000);
  await stopReading();
  return { ...made, ...app };
}

/** The same with a photo of a page, so that there is something to ask about. */
async function deviceAfterPage(): Promise<Device & OpenApp> {
  const made = device(undefined, explorer);
  made.server.holdSignIn(explorer);
  const app = await made.open();
  await screen.findByRole("button", { name: "Open The Fox and the Crow" });
  await startReading();
  made.clock.advance(20 * 60_000);
  press("Stop reading");
  await heading("Show your pages");
  app.logic.scanning.add(pagePhoto());
  await settled();
  press("Done");
  await heading("What did you read?");
  return { ...made, ...app };
}

function main(): string {
  return screen.getByRole("main").textContent;
}

function button(name: string): HTMLElement | null {
  return screen.queryByRole("button", { name });
}

async function offered(made: OpenApp): Promise<void> {
  await waitFor(() => {
    made.scheduler.runNext();
    expect(screen.getByRole("button", { name: answerQuestions })).toBeDefined();
  });
}

async function skip(made: OpenApp): Promise<void> {
  press(skipAction);
  await heading("Well done!");
  await made.logic.reading.flush();
  await settled();
}

test("SCREEN-106 the summary screen of the tier explorer offers the skip with its cost, beside one primary action", async () => {
  await deviceAfterReading();

  const skipButton = screen.getByRole("button", { name: skipAction });
  expect(main()).toContain(cost);
  expect(document.getElementById(skipButton.getAttribute("aria-describedby") ?? "")?.textContent).toBe(cost);
  expect(skipButton.className).toBe("quiet");
  expect(screen.getByRole("button", { name: "Hand in" }).getAttribute("aria-disabled")).toBe("true");
});

test("SCREEN-106 the tier navigator is offered no skip", async () => {
  await deviceAfterReading(bookworm);

  expect(button(skipAction)).toBeNull();
  expect(main()).not.toContain(cost);
});

test("SCREEN-106 SCREEN-107 the skip goes on at once to the screen with Back and the hint, and the questions follow", async () => {
  const made = await deviceAfterPage();
  enter(summaryLabel, "A fox");

  await skip(made);

  expect(main()).toContain("Your reading is saved.");
  expect(main()).not.toContain("Your summary");
  expect(main()).toContain(hint);
  expect(button("Back")).not.toBeNull();
  await offered(made);
  // The score has no part for a summary.
  await waitFor(() => {
    expect(main()).toContain("You earned 40 dog-ears.");
  });
  // The inferential questions are asked too.
  press(answerQuestions);
  await heading("Questions");
  expect(main()).toContain("Question 1 of 5");
});

test("SCREEN-107 SCREEN-009 Back shows the summary screen with the typed text, and Back there leads back", async () => {
  const made = await deviceAfterPage();
  enter(summaryLabel, "A fox");
  await skip(made);

  press("Back");
  await heading("What did you read?");

  expect(valueOf(summaryLabel)).toBe("A fox");
  expect(main()).toContain("The Fox and the Crow");
  expect(main()).toContain("You read 1 page for 20 minutes.");
  expect(main()).toContain(cost);
  for (const absent of ["Read on", "Finish later", "Show photos"]) {
    expect(button(absent)).toBeNull();
  }
  expect(screen.getByRole("main").querySelector(".moment")?.textContent).not.toBe("");
  press("Back");
  await heading("Well done!");

  press("Back");
  await heading("What did you read?");
  press(skipAction);
  await heading("Well done!");
});

test("SCREEN-107 a summary that is handed in after Back shows its points, and Back and the hint are gone", async () => {
  const made = await deviceAfterPage();
  await skip(made);
  await offered(made);
  press("Back");
  await heading("What did you read?");
  enter(summaryLabel, "A fox outwits a crow.");

  press("Hand in");
  await heading("Well done!");

  await waitFor(() => {
    expect(main()).toContain("Your summary is saved.");
    expect(main()).toContain("You earned 55 dog-ears.");
  });
  expect(button("Back")).toBeNull();
  expect(main()).not.toContain(hint);
  await offered(made);
});

test("SCREEN-107 the first answer takes Back and the hint away", async () => {
  const made = await deviceAfterPage();
  await skip(made);
  await offered(made);
  press(answerQuestions);
  await heading("Questions");
  press("The crow");
  press("Back");
  await heading("Well done!");

  expect(button("Back")).toBeNull();
  expect(main()).not.toContain(hint);
});

test("SCREEN-107 after Done the book screen offers to write the summary, and leads back there", async () => {
  const made = await deviceAfterPage();
  await skip(made);
  await offered(made);
  press("Done");
  await heading("Books");
  await openBook();

  await waitFor(() => {
    expect(button(answerQuestions)).not.toBeNull();
  });
  const writeButton = screen.getByRole("button", { name: write });
  expect(writeButton.className).toBe("quiet");
  expect(main()).toContain(hint);
  press(write);
  await heading("What did you read?");
  press("Back");
  await heading("The Fox and the Crow");

  press(write);
  await heading("What did you read?");
  enter(summaryLabel, "A fox outwits a crow.");
  press("Hand in");
  await heading("Well done!");
  expect(button("Back")).toBeNull();
});

test("SCREEN-107 the first answer at the book takes the button and the hint away", async () => {
  const made = await deviceAfterPage();
  await skip(made);
  await offered(made);
  press("Done");
  await heading("Books");
  await openBook();
  await waitFor(() => {
    expect(button(answerQuestions)).not.toBeNull();
  });
  press(answerQuestions);
  await heading("Questions");
  await waitFor(() => {
    expect(button("The crow")).not.toBeNull();
  });
  press("The crow");
  press("Back");
  await heading("The Fox and the Crow");

  expect(button(write)).toBeNull();
  expect(main()).not.toContain(hint);
});
