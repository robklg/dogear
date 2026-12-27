import { fireEvent, screen, waitFor } from "@testing-library/preact";
import { expect, test, vi } from "vitest";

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

const day = 24 * 60 * minutes;

test("SCREEN-084 the balance leads to the themes, and Back returns to the books", async () => {
  const made = device();
  made.server.holdSignIn(bookworm);
  made.server.givePoints(bookworm, 240);
  await made.open();
  await heading("Books");

  fireEvent.click(await screen.findByRole("link", { name: "You have 240 dog-ears." }));
  await heading("Colours");
  press("Back");

  expect(await heading("Books")).toBeDefined();
});

test.each([
  ["has earned nothing", 0],
  ["spent everything", 700],
])("SCREEN-084 for a reader who %s the books screen has no balance and no way to the themes", async (_told, given) => {
  const made = device();
  made.server.holdSignIn(bookworm);
  if (given > 0) {
    made.server.givePoints(bookworm, given);
    await made.server.buyTheme("meadow", given);
  }
  await made.open();
  await heading("Books");
  await settled();

  expect(main()).not.toContain("dog-ear");
  expect(screen.getAllByRole("link").map((link) => link.getAttribute("href"))).not.toContain("/themes");
});

test("SCREEN-061 the screen of a household without books shows no streak", async () => {
  const made = device([]);
  made.server.holdSignIn(bookworm);
  const streak = { days: 4, lastDay: "2026-03-14" };
  vi.spyOn(made.server, "getBalance").mockResolvedValue({ kind: "confirmed", data: { points: 240, streak } });
  await made.open();
  await heading("Books");
  await settled();

  expect(main()).not.toContain("streak");
});

/** Read for so long on the books screen, hand in, and stay on the screen of the submitted reading session. */
async function readFor(made: Device & OpenApp, length: number): Promise<void> {
  await startReading();
  made.clock.advance(length * minutes);
  await stopReading();
  enter(summaryLabel, "A fox outwits a crow.");
  press("Hand in");
  await heading("Well done!");
  await settled();
}

async function done(): Promise<void> {
  press("Done");
  await heading("Books");
  await settled();
}

test("SCREEN-062 twenty minutes show the streak on the submitted screen, and SCREEN-061 on the books screen", async () => {
  const made = await deviceOfBookworm();
  await readFor(made, 20);

  await waitFor(() => {
    expect(main()).toContain("Your reading streak: 1 day.");
  });
  await done();
  expect(main()).toContain("Your reading streak: 1 day.");
});

test("SCREEN-062 ten minutes twice show none, and fifteen more on the same day show it", async () => {
  const made = await deviceOfBookworm();
  for (const length of [10, 10]) {
    await readFor(made, length);
    expect(main()).not.toContain("streak");
    await done();
    expect(main()).not.toContain("streak");
  }

  await readFor(made, 15);

  await waitFor(() => {
    expect(main()).toContain("Your reading streak: 1 day.");
  });
});

test("SCREEN-061 the streak counts its days, and after a missed day only the balance shows", async () => {
  const made = await deviceOfBookworm();
  for (const passed of [0, day, day, day]) {
    made.clock.advance(passed);
    await readFor(made, 20);
    await done();
  }
  expect(main()).toContain("Your reading streak: 4 days.");

  made.clock.advance(day);
  await readFor(made, 5);
  expect(main()).not.toContain("Your reading streak");
  await done();
  expect(main()).toContain("Your reading streak: 4 days.");

  made.clock.advance(day);
  await made.logic.wake();
  await settled();

  expect(main()).not.toContain("streak");
  expect(main()).toContain("dog-ears");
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
