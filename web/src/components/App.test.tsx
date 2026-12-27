import { render, screen, waitFor } from "@testing-library/preact";
import { expect, test } from "vitest";

import * as api from "../api";
import { createLogic } from "../logic";
import { locale } from "../messages";
import { knownLanguage } from "../mock/language";
import { mockHouseholdHandlers } from "../mock/household";
import { device, enter, follow, heading, press, said, signInAsBookworm, startReading, stopReading } from "../test/app";
import { fakeClock, fakeCoverPixels, fakeCoverStore,fakeHistory, fakeScheduler, fakePhotoScaler, fakePhotoStore, fakeStorage, fakeUuidSource } from "../test/fakes";
import { mockApi } from "../test/setup";
import { App } from "./App";

const summaryLabel = "Say in your own words what happened.";

/** Wait for the screen with this heading, and check what holds for every screen. */
async function shown(name: string): Promise<void> {
  const title = await heading(name);
  await waitFor(() => {
    expect(document.activeElement).toBe(title);
  });
  expect(screen.getAllByRole("heading", { level: 1 })).toHaveLength(1);
  expect(screen.getAllByRole("main")).toHaveLength(1);
}

test("SCREEN-001 the focus moves to the one heading of each screen of the flow", async () => {
  const { open } = device();
  await open();

  await shown("Sign in");
  signInAsBookworm();
  await shown("Books");
  press("Open The Fox and the Crow");
  await shown("The Fox and the Crow");
  press("Start reading The Fox and the Crow");
  await shown("You are reading");
  press("Stop reading");
  await shown("Show your pages");
  press("Skip");
  await shown("What did you read?");
  enter(summaryLabel, "A fox outwits a crow.");
  press("Hand in");
  await shown("Well done!");
  press("Done");
  await shown("Books");
  follow("Your account");
  await shown("Your account");
  press("Sign out");
  await shown("Sign in");
});

test("SCREEN-001 the focus is on the heading while the app asks who is signed in", async () => {
  const { server, open } = device();
  server.goDown();

  await open();

  await shown("Just a moment");
});

test("the app says that it connects, and says so when the core server does not answer", async () => {
  const { server, open } = device();
  server.goDown();
  server.pause();
  const opening = open();
  await heading("Just a moment");
  expect(said().statuses).toEqual(["Connecting…"]);

  server.resume();
  const { scheduler } = await opening;
  await waitFor(() => {
    expect(said().statuses).toEqual(["The app cannot reach its server. It keeps trying."]);
  });

  server.comeUp();
  scheduler.runNext();
  await heading("Sign in");
});

test("the app greets the account that is signed in, and no account before that", async () => {
  const { open } = device();
  await open();
  await heading("Sign in");
  expect(screen.getByRole("banner").textContent).toBe("Dogear");

  signInAsBookworm();
  await heading("Books");
  expect(screen.getByRole("link", { name: "Your account" }).textContent).toBe("B");
  expect(screen.getByRole("banner").textContent).not.toContain("Hello, Bookworm!");

  follow("Your account");

  await heading("Your account");
  expect(screen.getByRole("main").textContent).toContain("Hello, Bookworm!");
  expect(screen.getByRole("link", { name: "Your account" }).getAttribute("aria-current")).toBe("page");
});

test("the app speaks Dutch in the Dutch locale", async () => {
  locale.value = "nl";
  const { open } = device();

  await open();

  expect(await heading("Inloggen")).toBeDefined();
  expect(screen.getByRole("button", { name: "Inloggen" })).toBeDefined();
});

test("a reader goes through the first flow against the mock API", async () => {
  mockApi.use(...mockHouseholdHandlers(fakeStorage()));
  const clock = fakeClock();
  const scheduler = fakeScheduler();
  const history = fakeHistory("/");
  const logic = createLogic({
    api,
    covers: { ofBook: api.bookCoverUrl, ofCandidate: api.catalogueCoverUrl },
    photos: fakePhotoScaler(),
    photoStore: fakePhotoStore(),
    coverStore: fakeCoverStore(),
    coverPixels: fakeCoverPixels(),
    storage: fakeStorage(),
    history,
    clock,
    scheduler,
    newId: fakeUuidSource(),
    bookLanguage: knownLanguage("en"),
    reload: () => undefined,
  });
  history.onMove(logic.navigation.follow);
  render(<App logic={logic} />);
  await logic.wake();

  await heading("Sign in");
  signInAsBookworm();

  // A new reader has no goal yet, so the onboarding comes first.
  await heading("Which language should the app speak?");
  press("Next");
  await heading("Which languages do you read in?");
  press("Next");
  await heading("Which colours should the app have?");
  press("Next");
  await heading("What do you want to get better at?");
  screen.getByRole("checkbox", { name: "Understanding what I read" }).click();
  await waitFor(() => {
    expect(screen.getByRole("button", { name: "Done" }).getAttribute("aria-disabled")).not.toBe("true");
  });
  press("Done");

  await heading("Books");
  await screen.findByRole("heading", { level: 2, name: "Which book are you reading?" });
  press("Add your book");
  await heading("Find your book");
  follow("Type it in yourself");
  await heading("Check your book");
  enter("Title", "The Fox and the Crow");
  enter("Number of pages (you can skip this)", "48");
  press("Add book");
  await screen.findByRole("button", { name: "Open The Fox and the Crow" });
  await startReading();
  clock.advance(20 * 60_000);
  await stopReading();
  enter(summaryLabel, "A fox outwits a crow.");
  press("Hand in");

  await heading("Well done!");
  await waitFor(() => {
    // No page was photographed, so there is nothing to ask about.
    expect(said().statuses).toEqual(["You earned 55 dog-ears."]);
  });
  expect(said().alerts).toEqual([]);
});

