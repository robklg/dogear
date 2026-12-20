import { screen, waitFor } from "@testing-library/preact";
import { expect, test } from "vitest";

import {
  deviceOfBookworm,
  enter,
  heading,
  press,
  said,
  submitIsHandled,
  valueOf,
  type Device,
  type OpenApp,
} from "../test/app";

const minutes = 60_000;
const summaryLabel = "Say in your own words what happened.";

/** A device on which bookworm has read for twenty minutes and stopped. */
async function deviceAfterReading(): Promise<Device & OpenApp> {
  const made = await deviceOfBookworm();
  press("Start reading The Fox and the Crow");
  await heading("You are reading");
  made.clock.advance(20 * minutes);
  press("Stop reading");
  await heading("What did you read?");
  return made;
}

test("the summary screen names the book and the reading time", async () => {
  await deviceAfterReading();

  const text = screen.getByRole("main").textContent;
  expect(text).toContain("The Fox and the Crow");
  expect(text).toContain("Your reading time: 20:00");
});

test("what a reader types is the draft of the summary", async () => {
  const { logic } = await deviceAfterReading();

  enter(summaryLabel, "A fox outwits");

  expect(logic.reading.session.value).toMatchObject({ kind: "awaitingSummary", draft: "A fox outwits" });
});

test("DEVICE-001 the draft of a summary is in the text area again after a reload", async () => {
  const { open, close } = await deviceAfterReading();
  enter(summaryLabel, "A fox outwits");
  close();

  await open();

  await heading("What did you read?");
  expect(valueOf(summaryLabel)).toBe("A fox outwits");
});

test("a reader who hands in the summary sees it as submitted", async () => {
  const { server } = await deviceAfterReading();
  enter(summaryLabel, "A fox outwits a crow.");

  press("Hand in");

  await heading("Well done!");
  expect(screen.getByRole("main").textContent).toContain("A fox outwits a crow.");
  await waitFor(() => {
    expect(server.received.at(-1)).toMatchObject({ kind: "summary", content: { text: "A fox outwits a crow." } });
  });
});

test("the app handles the summary form, so the browser does not send it and load the page again", async () => {
  await deviceAfterReading();

  expect(submitIsHandled("What did you read?")).toBe(true);
  expect(await heading("Well done!")).toBeDefined();
});

test("SCREEN-004 a summary that the core server rejects comes back with its text and the message of the code", async () => {
  const { server } = await deviceAfterReading();
  server.rejectNext("summary", "summary_too_long");
  enter(summaryLabel, "A fox outwits a crow, at length.");

  press("Hand in");

  await waitFor(() => {
    expect(said().alerts).toEqual(["Your summary is too long. Make it shorter."]);
  });
  await heading("What did you read?");
  expect(valueOf(summaryLabel)).toBe("A fox outwits a crow, at length.");

  enter(summaryLabel, "A fox outwits a crow.");
  press("Hand in");
  await heading("Well done!");
  expect(said().alerts).toEqual([]);
});
