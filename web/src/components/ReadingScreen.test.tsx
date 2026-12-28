import { screen, waitFor, within } from "@testing-library/preact";
import { expect, test } from "vitest";

import {
  bookworm,
  device,
  deviceOfBookworm,
  fox,
  enter,
  heading,
  liveRegion,
  press,
  said,
  startReading,
  stopReading,
  type Device,
  type OpenApp,
} from "../test/app";

const minutes = 60_000;
const summaryLabel = "Say in your own words what happened.";
const unsent = "The app cannot reach its server. Your reading is safe on this device, and the app keeps trying.";

/** A device on which bookworm reads the book of the household. */
async function deviceOfReader(): Promise<Device & OpenApp> {
  const made = await deviceOfBookworm();
  await startReading();
  return made;
}

function readingTime(): string | null {
  return screen.getByRole("timer", { name: "Reading time" }).textContent;
}

test("SCREEN-007 the reading screen shows a plain cover with the title of a book that has no cover", async () => {
  await deviceOfReader();

  expect(screen.getByRole("main").querySelector(".cover-title")?.textContent).toBe("The Fox and the Crow");
  expect(screen.getByRole("main").querySelector("img")).toBeNull();
});

test("the reading screen names the book and shows the elapsed reading time", async () => {
  const { clock, logic } = await deviceOfReader();
  expect(screen.getByRole("main").textContent).toContain("The Fox and the Crow");
  expect(readingTime()).toBe("0:00");

  clock.advance(20 * minutes + 5_000);
  logic.reading.tick();

  await waitFor(() => {
    expect(readingTime()).toBe("20:05");
  });
});

test("SCREEN-008 the reading screen is dark, has no app bar and offers to stop, to pause and the camera", async () => {
  await deviceOfReader();

  const main = screen.getByRole("main");
  expect(main.getAttribute("data-theme")).toBe("dark");
  expect(screen.queryByRole("banner")).toBeNull();
  expect(screen.queryByRole("button", { name: "Sign out" })).toBeNull();
  expect(main.textContent).toContain("The Fox and the Crow");
  expect(main.textContent).toContain("Put your phone down. The time keeps counting.");
  expect(screen.getByRole("timer", { name: "Reading time" })).toBeDefined();
  expect(
    within(main)
      .getAllByRole("button")
      .map((button) => button.getAttribute("aria-label") ?? button.textContent),
  ).toEqual(["Pause", "Photograph pages", "Stop reading"]);

  await stopReading();

  expect(screen.getByRole("banner")).toBeDefined();
  expect(screen.getByRole("main").hasAttribute("data-theme")).toBe(false);
});

test("SCREEN-008 SCREEN-054 the reading screen stays dark for an account with the light theme", async () => {
  const { server, open } = device([fox], { ...bookworm, theme: "light" });
  server.holdSignIn({ ...bookworm, theme: "light" });
  const { logic } = await open();
  await heading("Books");
  await startReading();

  expect(logic.theme.value).toBe("light");
  // The theme of the screen stands over that of the page (app.css).
  expect(screen.getByRole("main").getAttribute("data-theme")).toBe("dark");
});

test("SCREEN-008 SCREEN-054 the reading screen is dark for an account with a further theme", async () => {
  const account = { ...bookworm, theme: "meadow" };
  const { server, open } = device([fox], account);
  server.holdSignIn(account);
  const { logic } = await open();
  await heading("Books");
  await startReading();

  expect(logic.theme.value).toBe("meadow");
  // The rule of a further theme stands aside while this screen shows (src/themes/index.css).
  expect(screen.getByRole("main").getAttribute("data-theme")).toBe("dark");
});

test("a reader who stops reading is asked for a summary", async () => {
  await deviceOfReader();

  await stopReading();

  expect(await heading("What did you read?")).toBeDefined();
});

test("SCREEN-002 an outage of the core server does not keep a reader from reading, stopping and submitting", async () => {
  const { server, clock, logic } = await deviceOfBookworm();
  server.goDown();

  await startReading();
  clock.advance(20 * minutes);
  await stopReading();
  enter(summaryLabel, "A fox outwits a crow.");
  press("Hand in");
  await heading("Well done!");

  server.comeUp();
  await logic.wake();
  expect(server.received.map((write) => write.kind)).toEqual(["start", "stop", "summary"]);
});

test("SCREEN-002 a reload during an outage shows the running reading session", async () => {
  const { server, clock, open, close } = await deviceOfReader();
  server.goDown();
  clock.advance(20 * minutes);
  close();

  await open();

  await heading("You are reading");
  expect(readingTime()).toBe("20:00");
  await stopReading();
  expect(await heading("What did you read?")).toBeDefined();
});

test("SCREEN-003 a write that waits for the core server is told as saved on the device until it is sent", async () => {
  const { server, logic } = await deviceOfBookworm();
  const regionsOfBooks = screen.getAllByRole("status");
  expect(said().statuses).toEqual([]);
  server.goDown();

  await startReading();
  await waitFor(() => {
    expect(said().statuses).toEqual([unsent]);
  });
  // Assistive technology announces text that appears in a region it knows.
  expect(regionsOfBooks).toContain(liveRegion("status", unsent));

  server.comeUp();
  await logic.wake();
  await waitFor(() => {
    expect(said().statuses).toEqual([]);
  });
});

test("a write that is under way to a core server that answers is not told as waiting", async () => {
  const { server, logic } = await deviceOfBookworm();
  server.pause();

  await startReading();

  expect(logic.reading.pendingWrites.value).toHaveLength(1);
  expect(said().statuses).toEqual([]);
  server.resume();
  await logic.reading.flush();
  expect(logic.reading.pendingWrites.value).toEqual([]);
  expect(said().statuses).toEqual([]);
});

test("SCREEN-007 the reading screen shows the cover of the book next to its title, as a decoration", async () => {
  await deviceOfBookworm([{ ...fox, hasCover: true }]);
  await startReading();

  const images = Array.from(screen.getByRole("main").querySelectorAll("img"));

  expect(images.map((image) => image.getAttribute("src"))).toEqual([`/api/books/${fox.id}/cover`]);
  expect(images[0]?.getAttribute("alt")).toBe("");
  expect(screen.getByRole("main").textContent).toContain("The Fox and the Crow");
});

test("SCREEN-007 the reading screen of a book without a cover shows the title alone", async () => {
  await deviceOfReader();

  expect(screen.getByRole("main").querySelectorAll("img")).toHaveLength(0);
});
