// The screens of a pause and of reading on.
import { screen, waitFor, within } from "@testing-library/preact";
import { expect, test } from "vitest";

import type { Account } from "../logic";
import { settled } from "../test/fakes";
import {
  bookworm,
  device,
  deviceOfBookworm,
  enter,
  follow,
  fox,
  heading,
  openBook,
  press,
  pressWithFocus,
  startReading,
  stopReading,
  valueOf,
  type Device,
  type OpenApp,
} from "../test/app";

const minutes = 60_000;
const summaryLabel = "Say in your own words what happened.";
const hint = "The time stands still until you read on.";

const buttons = (): (string | null)[] =>
  within(screen.getByRole("main"))
    .getAllByRole("button")
    .map((button) => button.textContent);
const time = (): string | null => screen.getByRole("timer", { name: "Reading time" }).textContent;

/** A device on which bookworm has read for ten minutes and paused. */
async function paused(): Promise<Device & OpenApp> {
  const made = await deviceOfBookworm();
  await startReading();
  made.clock.advance(10 * minutes);
  press("Pause");
  await heading("Paused");
  return made;
}

async function leaveForLater(): Promise<void> {
  press("Finish later");
  await heading("Books");
}

async function openUnfinishedBook(): Promise<void> {
  press("Open The Fox and the Crow, with an unfinished reading session");
  await heading("The Fox and the Crow");
}

test("SCREEN-092 the paused screen is dark, has no app bar and offers to read on, to stop and to finish later", async () => {
  const made = await paused();
  made.clock.advance(60 * minutes);
  made.logic.reading.tick();

  const main = screen.getByRole("main");
  expect(main.getAttribute("data-theme")).toBe("dark");
  expect(screen.queryByRole("banner")).toBeNull();
  expect(main.textContent).toContain("The Fox and the Crow");
  expect(main.textContent).toContain(hint);
  expect(time()).toBe("10:00");
  // The button of the camera holds an icon and no words.
  expect(buttons()).toEqual(["Finish later", "Stop reading", "", "Read on"]);
});

test("SCREEN-092 SCREEN-054 the paused screen stays dark for an account with the light theme", async () => {
  const account: Account = { ...bookworm, theme: "light" };
  const made = device([fox], account);
  made.server.holdSignIn(account);
  await made.open();
  await heading("Books");
  await startReading();

  press("Pause");
  await heading("Paused");

  expect(screen.getByRole("main").getAttribute("data-theme")).toBe("dark");
});

test("SCREEN-092 each change between reading and a pause puts the focus on the heading", async () => {
  const made = await deviceOfBookworm();
  await startReading();

  pressWithFocus(screen.getByRole("button", { name: "Pause" }));
  const title = await heading("Paused");
  await waitFor(() => {
    expect(document.activeElement).toBe(title);
  });
  expect(made.logic.reading.session.value.kind).toBe("paused");

  pressWithFocus(screen.getByRole("button", { name: "Read on" }));
  const running = await heading("You are reading");
  await waitFor(() => {
    expect(document.activeElement).toBe(running);
  });
  expect(screen.queryByRole("button", { name: "Finish later" })).toBeNull();
});

test("SCREEN-092 a paused reading session can be stopped", async () => {
  await paused();

  await stopReading();

  expect(screen.getByRole("banner")).toBeDefined();
});

test("SCREEN-029 SCREEN-030 a paused one is left for later, gone on with, or read on from the book screen", async () => {
  const made = await paused();
  await leaveForLater();
  await openUnfinishedBook();

  press("Go on");
  await heading("Paused");
  await leaveForLater();
  await openUnfinishedBook();
  made.clock.advance(60 * minutes);
  press("Read on");

  await heading("You are reading");
  expect(time()).toBe("10:00");
});

test("SCREEN-029 none is read on from the book screen while its timer runs", async () => {
  const made = await deviceOfBookworm();
  await made.server.startReadingSession("00000000-0000-4000-8000-0000000000e1", {
    bookId: made.server.books[0]?.id ?? "",
    startedAt: new Date(made.clock.now()).toISOString(),
  });
  await openBook();
  await settled();
  await settled();

  await screen.findByRole("button", { name: "Go on" });
  expect(screen.queryByRole("button", { name: "Read on" })).toBeNull();
});

test("SCREEN-030 each of two unfinished reading sessions has its own way to read on", async () => {
  const made = await deviceOfBookworm();
  const bookId = made.server.books[0]?.id ?? "";
  for (const nth of [1, 2]) {
    const id = `00000000-0000-4000-8000-0000000000e${String(nth)}`;
    const startedAt = new Date(made.clock.now() + nth * minutes).toISOString();
    await made.server.startReadingSession(id, { bookId, startedAt });
    await made.server.stopReading(id, { stoppedAt: new Date(made.clock.now() + (nth + 5) * minutes).toISOString() });
  }
  await openBook();
  await settled();
  await settled();

  await waitFor(() => {
    expect(screen.getAllByRole("button", { name: "Read on" })).toHaveLength(2);
  });
  expect(screen.getAllByRole("button", { name: "Go on" })).toHaveLength(2);
});

test("SCREEN-093 SCAN-008 the photos and the summary offer to read on, and the draft stands", async () => {
  await deviceOfBookworm();
  await startReading();
  press("Stop reading");
  await heading("Show your pages");

  press("Read on");
  await heading("You are reading");
  await stopReading();
  enter(summaryLabel, "A fox outwits a crow.");
  press("Read on");
  await heading("You are reading");
  press("Stop reading");

  // Reading on shows the photos again before the summary.
  await heading("Show your pages");
  press("Skip");
  await heading("What did you read?");
  expect(valueOf(summaryLabel)).toBe("A fox outwits a crow.");
});

test("SCREEN-093 the words of a reading session offer to read on", async () => {
  const reader: Account = { ...bookworm, goals: ["vocabulary"] };
  const made = device([fox], reader);
  made.server.holdSignIn(reader);
  await made.open();
  await heading("Books");
  await startReading();
  press("Stop reading");
  await heading("Show your pages");
  press("Skip");
  await heading("Which words were new to you?");

  press("Read on");

  await heading("You are reading");
});

test("SCREEN-065 after a stop the statistics show the weeks of the first reading session, without a graph", async () => {
  const made = await deviceOfBookworm();
  await startReading();
  made.clock.advance(20 * minutes);
  await stopReading();
  await leaveForLater();

  follow("Your progress");
  await heading("Your progress");
  await settled();

  const main = screen.getByRole("main");
  await waitFor(() => {
    expect(main.textContent).toContain("20 min");
  });
  expect(screen.queryByRole("combobox")).toBeNull();
});
