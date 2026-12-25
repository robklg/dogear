import { screen, waitFor, within } from "@testing-library/preact";
import { expect, test } from "vitest";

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

test("the score is the centre of the submitted screen: its own live region, in place of the notices", async () => {
  const { server, scheduler } = await deviceAfterSummary();
  const main = screen.getByRole("main");
  await waitFor(() => {
    expect(within(main).getByRole("status").textContent).toBe("Your score is on its way…");
  });
  const region = within(main).getByRole("status");
  expect(said().statuses).toEqual(["Your score is on its way…"]);

  server.assess();
  scheduler.runNext();

  await waitFor(() => {
    expect(region.textContent).toBe("Your score: 70 out of 100.");
  });
  expect(within(main).getByRole("status")).toBe(region);
  expect(said().statuses).toEqual(["Your score: 70 out of 100."]);
});

test("the assessment is told as on its way, and as a score when it arrives", async () => {
  const { server, scheduler } = await deviceAfterSummary();
  await waitFor(() => {
    expect(said().statuses).toEqual(["Your score is on its way…"]);
  });
  await waitFor(() => {
    expect(scheduler.delays()).toEqual([1_000]);
  });

  server.assess();
  scheduler.runNext();

  await waitFor(() => {
    expect(said().statuses).toEqual(["Your score: 70 out of 100."]);
  });
});

test("SCREEN-003 a summary that waits for the core server is told as saved on the device, and no assessment yet", async () => {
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
    expect(said().statuses).toEqual(["Your score: 70 out of 100."]);
  });
});

test("a reader who comes back after a reload sees the summary and the score of the last reading session", async () => {
  const { server, open, close } = await deviceAfterSummary();
  close();
  server.assess();

  await open();

  await heading("Well done!");
  expect(screen.getByRole("main").textContent).toContain("A fox outwits a crow.");
  await waitFor(() => {
    expect(said().statuses).toEqual(["Your score: 70 out of 100."]);
  });
});

test("a score that arrives after the reader went back to the books is told there", async () => {
  const { server, scheduler } = await deviceAfterSummary();
  await waitFor(() => {
    expect(scheduler.delays()).toEqual([1_000]);
  });

  press("Done");
  await heading("Books");
  expect(said().statuses).toEqual(["Your score is on its way…"]);
  const region = liveRegion("status", "Your score is on its way…");
  server.assess();
  scheduler.runNext();

  await waitFor(() => {
    expect(said().statuses).toEqual(["Your score: 70 out of 100."]);
  });
  expect(liveRegion("status", "Your score: 70 out of 100.")).toBe(region);
});

test("the score goes from the books when the next reading session starts", async () => {
  const { server, scheduler } = await deviceAfterSummary();
  await waitFor(() => {
    expect(scheduler.delays()).toEqual([1_000]);
  });
  server.assess();
  scheduler.runNext();
  press("Done");
  await heading("Books");
  await waitFor(() => {
    expect(said().statuses).toEqual(["Your score: 70 out of 100."]);
  });

  press("Start reading The Fox and the Crow");
  await heading("Where you are");
  press("Start reading The Fox and the Crow");
  await heading("You are reading");

  expect(said().statuses).toEqual([]);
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
