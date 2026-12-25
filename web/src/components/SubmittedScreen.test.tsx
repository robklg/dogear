import { screen, waitFor, within } from "@testing-library/preact";
import { expect, test } from "vitest";

import { pagePhoto, settled } from "../test/fakes";
import {
  deviceOfBookworm,
  enter,
  heading,
  liveRegion,
  press,
  said,
  stopReading,
  type Device,
  type OpenApp,
} from "../test/app";

const minutes = 60_000;
const summaryLabel = "Say in your own words what happened.";
const unsent = "The app cannot reach its server. Your reading is safe on this device, and the app keeps trying.";
// Twenty minutes without a photo, in the highest tier.
const points = "You earned 10 points.";
const made30 = "Your questions are being made…";
// The same with a photo.
const pagePoints = "You earned 40 points.";

/** Read for twenty minutes and hand in a summary. */
async function readAndSummarize(clock: Device["clock"]): Promise<void> {
  press("Start reading The Fox and the Crow");
  await heading("You are reading");
  clock.advance(20 * minutes);
  await stopReading();
  enter(summaryLabel, "A fox outwits a crow.");
  press("Hand in");
  await heading("Well done!");
}

async function deviceAfterSummary(): Promise<Device & OpenApp> {
  const made = await deviceOfBookworm();
  made.server.withholdAssessments();
  await readAndSummarize(made.clock);
  return made;
}

test("the submitted screen shows the reading time in words and the summary", async () => {
  await deviceAfterSummary();

  const text = screen.getByRole("main").textContent;
  expect(text).toContain("You read for 20 minutes.");
  expect(text).toContain("Your summary is saved.");
  expect(text).toContain("A fox outwits a crow.");
});

/** As `deviceAfterSummary`, with a photo of a page, so that there is something to ask about. */
async function deviceAfterPage(): Promise<Device & OpenApp> {
  const made = await deviceOfBookworm();
  made.server.withholdAssessments();
  press("Start reading The Fox and the Crow");
  await heading("You are reading");
  made.clock.advance(20 * minutes);
  press("Stop reading");
  await heading("Show your pages");
  made.logic.scanning.add(pagePhoto());
  await settled();
  press("Done");
  await heading("What did you read?");
  enter(summaryLabel, "A fox outwits a crow.");
  press("Hand in");
  await heading("Well done!");
  return made;
}

test("SCREEN-038 while the questions are made, the screen says so beside the score and Done works", async () => {
  await deviceAfterPage();
  const main = screen.getByRole("main");

  await waitFor(() => {
    expect(said().statuses).toEqual([pagePoints, made30]);
  });
  expect(within(main).getAllByRole("status").map((region) => region.textContent)).toEqual([pagePoints, made30]);
  press("Done");

  expect(await heading("Books")).toBeDefined();
  expect(said().statuses).toEqual([]);
});

test("SCREEN-038 questions that take long are told of, with a button to look again", async () => {
  const { server, scheduler } = await deviceAfterPage();
  const slow = "This takes longer than usual. Your questions will wait at your book.";
  await waitFor(() => {
    expect(said().statuses).toEqual([pagePoints, made30]);
  });

  // The retries of the read run until the wait of 30 seconds is over.
  await waitFor(() => {
    scheduler.runNext();
    expect(said().statuses).toEqual([pagePoints, slow]);
  });
  server.assess();
  press("Look again");

  await waitFor(() => {
    expect(screen.queryByRole("button", { name: "Look again" })).toBeNull();
  });
});

test("SCREEN-003 a summary that waits for the core server is told as saved on the device, and no score yet", async () => {
  const { server, clock, logic } = await deviceOfBookworm();
  const regionsOfBooks = screen.getAllByRole("status");
  server.goDown();

  await readAndSummarize(clock);
  await waitFor(() => {
    expect(said().statuses).toEqual([unsent]);
  });
  expect(regionsOfBooks).toContain(liveRegion("status", unsent));

  server.comeUp();
  await logic.wake();
  await waitFor(() => {
    expect(said().statuses).toContain(points);
  });
});

test("a reader who comes back after a reload sees the summary and the score of the last reading session", async () => {
  const { open, close } = await deviceAfterSummary();
  close();

  await open();

  await heading("Well done!");
  expect(screen.getByRole("main").textContent).toContain("A fox outwits a crow.");
  await waitFor(() => {
    expect(said().statuses).toContain(points);
  });
});

test("the submitted screen does not call a summary saved that the core server rejected", async () => {
  const { server, clock, logic } = await deviceOfBookworm();
  server.goDown();
  await readAndSummarize(clock);
  expect(screen.getByRole("main").textContent).toContain("Your summary is saved.");
  server.comeUp();
  server.rejectNext("start", "reading_session_conflict");

  await logic.wake();

  await waitFor(() => {
    expect(said().alerts).toHaveLength(1);
  });
  expect(await heading("Well done!")).toBeDefined();
  expect(screen.getByRole("main").textContent).not.toContain("Your summary is saved.");
  expect(said().statuses).toEqual([]);
});

test("a reader goes back to the books and starts the next reading session", async () => {
  await deviceAfterSummary();

  press("Done");
  await heading("Books");
  press("Start reading The Fox and the Crow");
  await heading("Where you are");
  press("Start reading The Fox and the Crow");

  expect(await heading("You are reading")).toBeDefined();
});
