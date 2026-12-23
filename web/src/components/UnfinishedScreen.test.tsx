import { screen, waitFor } from "@testing-library/preact";
import { afterEach, expect, test } from "vitest";

import { knownLanguage } from "../mock/language";
import { locale } from "../messages";
import { deviceOfBookworm, enter, fox, heading, press, pressWithFocus, valueOf, type Device, type OpenApp } from "../test/app";
import { fakeBookId } from "../test/fakes";

const summaryLabel = "Say in your own words what happened.";
const summary = "A fox outwits a crow.";
const elsewhere = "00000000-0000-4000-8000-0000000000e1";
const startedAt = "2026-03-14T15:00:00.000Z";
const warning =
  "This deletes the reading session you did not finish, with its time, photos and text, on every device.";

afterEach(() => {
  locale.value = "en";
});

function main(): string {
  return screen.getByRole("main").textContent;
}

/** Bookworm read for twenty minutes, wrote a text and finishes later. */
async function finishedLater(): Promise<Device & OpenApp> {
  const made = await deviceOfBookworm();
  press("Start reading The Fox and the Crow");
  await heading("You are reading");
  made.clock.advance(20 * 60_000);
  press("Stop reading");
  await heading("Show your pages");
  press("Skip");
  await heading("What did you read?");
  enter(summaryLabel, summary);
  press("Finish later");
  await heading("Books");
  return made;
}

test("SCREEN-029 a reader can finish later from the pages and from the summary, but not while the time runs", async () => {
  await deviceOfBookworm();
  press("Start reading The Fox and the Crow");
  await heading("You are reading");
  expect(screen.queryByRole("button", { name: "Finish later" })).toBeNull();
  press("Stop reading");
  await heading("Show your pages");

  press("Finish later");

  await heading("Books");
  expect(screen.getByRole("button", { name: "Go on reading The Fox and the Crow" })).toBeDefined();
});

test("SCREEN-030 the cover and the button open the unfinished reading session, which goes on where it was", async () => {
  await finishedLater();
  for (const name of ["Open The Fox and the Crow", "Go on reading The Fox and the Crow"]) {
    press(name);
    await heading("Go on reading?");
    expect(main()).toContain("You read for 20 minutes.");
    expect(main()).toContain(summary);
    press("Back");
    await heading("Books");
  }

  press("Open The Fox and the Crow");
  await heading("Go on reading?");
  press("Go on");

  await heading("What did you read?");
  expect(valueOf(summaryLabel)).toBe(summary);
});

test("SCREEN-010 the cover starts to read a book without an unfinished reading session", async () => {
  await deviceOfBookworm();

  press("Open The Fox and the Crow");

  expect(await heading("You are reading")).toBeDefined();
});

test("SCREEN-030 a new one starts only after the warning, which takes the focus", async () => {
  const { server } = await finishedLater();
  press("Open The Fox and the Crow");
  await heading("Go on reading?");

  press("Start a new one");
  await waitFor(() => {
    expect(document.activeElement?.textContent).toBe(warning);
  });
  press("Keep it");
  await waitFor(() => {
    expect(main()).not.toContain(warning);
  });
  expect(server.received.map(({ kind }) => kind)).toEqual(["start", "stop"]);

  press("Start a new one");
  pressWithFocus(await screen.findByRole("button", { name: "Yes, delete it and start" }));

  expect(document.activeElement).toBe(await heading("You are reading"));
  await waitFor(() => {
    expect(server.received.map(({ kind }) => kind)).toEqual(["start", "stop", "discard", "start"]);
  });
});

test("SCREEN-030 several of one book each have their own way on, and the warning names their number", async () => {
  const { server, logic } = await finishedLater();
  await server.startReadingSession(elsewhere, { bookId: fox.id, startedAt });
  await logic.wake();

  press("Open The Fox and the Crow");
  await heading("Go on reading?");

  expect(screen.getAllByRole("button", { name: "Go on" })).toHaveLength(2);
  expect(main()).toContain("You did not finish 2 reading sessions.");
  expect(main()).toContain("The time is still counting.");
  expect(main()).toContain("Your text and unsent photos are on the device where you left them.");
  press("Start a new one");
  expect(await screen.findByRole("button", { name: "Yes, delete them and start" })).toBeDefined();
  expect(main()).toContain("This deletes the 2 reading sessions you did not finish");
});

test("DEVICE-012 a reader who stops one that ended on another device is told so", async () => {
  const { server } = await deviceOfBookworm();
  press("Start reading The Fox and the Crow");
  await heading("You are reading");
  await waitFor(() => {
    expect(server.received).toHaveLength(1);
  });
  await server.discardReadingSession(server.received[0]?.readingSessionId ?? "");

  press("Stop reading");

  const told = "This reading session already ended on another device, so your time here is not saved.";
  await waitFor(() => {
    expect(screen.getAllByRole("status").map(({ textContent }) => textContent)).toContain(told);
  });
  await heading("Books");
  locale.value = "nl";
  await waitFor(() => {
    expect(screen.getAllByRole("status").map(({ textContent }) => textContent)).toContain(
      "Deze leessessie was al beëindigd op een ander apparaat. Je leestijd van hier is niet bewaard.",
    );
  });
});

test("SCREEN-030 the cover of another book tells that it has one", async () => {
  const lighthouse = { ...fox, id: fakeBookId(2), title: "The Lighthouse Cat", language: knownLanguage("en") };
  const { server, logic } = await deviceOfBookworm([fox, lighthouse]);
  await server.startReadingSession(elsewhere, { bookId: fox.id, startedAt });
  await logic.wake();

  const name = "Choose The Fox and the Crow, with an unfinished reading session";
  expect(await screen.findByRole("button", { name })).toBeDefined();
});

test("SCREEN-030 the screen speaks Dutch", async () => {
  await finishedLater();
  locale.value = "nl";

  (await screen.findByRole("button", { name: "Verder lezen in The Fox and the Crow" })).click();

  await heading("Verder lezen?");
  expect(main()).toContain("Je hebt 20 minuten gelezen.");
  expect(main()).toContain("Begonnen op zaterdag 14 maart");
});
