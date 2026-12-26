import { screen, waitFor } from "@testing-library/preact";
import { expect, test } from "vitest";

import { settled } from "../test/fakes";
import {
  deviceOfBookworm,
  enter,
  heading,
  openBook,
  press,
  said,
  startReading,
  stopReading,
  type Device,
  type OpenApp,
  device,
  bookworm,
} from "../test/app";

const minutes = 60_000;
const summaryLabel = "Say in your own words what happened.";

async function handIn(made: Device & OpenApp): Promise<void> {
  await startReading();
  made.clock.advance(20 * minutes);
  await stopReading();
  enter(summaryLabel, "A fox outwits a crow.");
  press("Hand in");
  await heading("Well done!");
}

function main(): string {
  return screen.getByRole("main").textContent;
}

test("SCREEN-060 the books screen shows the balance once something is earned, and not before", async () => {
  const made = await deviceOfBookworm();
  expect(main()).not.toContain("dog-ear");

  await handIn(made);
  press("Done");
  await heading("Books");

  await waitFor(() => {
    expect(main()).toContain("You have 55 dog-ears.");
  });
});

test("SCREEN-060 the screen of a household without books shows no balance", async () => {
  const made = device([]);
  made.server.holdSignIn(bookworm);
  await made.open();
  await heading("Books");
  await settled();

  expect(main()).not.toContain("dog-ear");
});

test("SCREEN-058 the submitted screen and the book screen tell the score, SCREEN-039", async () => {
  const made = await deviceOfBookworm();
  await handIn(made);

  await waitFor(() => {
    expect(said().statuses).toContain("You earned 55 dog-ears.");
  });
  expect(main()).toContain("reading40");
  expect(main()).toContain("summary15");
  press("Done");
  await heading("Books");

  await openBook();

  await waitFor(() => {
    expect(main()).toContain("You earned 55 dog-ears.");
  });
});

test("SCREEN-059 SCREEN-039 a reading session without a score shows none, and everything else of it", async () => {
  const made = await deviceOfBookworm();
  await handIn(made);
  made.server.loseDays();
  press("Done");
  await heading("Books");

  await openBook();
  await settled();

  await waitFor(() => {
    expect(main()).toContain("You read for 20 minutes.");
  });
  expect(main()).not.toContain("dog-ear");
});
