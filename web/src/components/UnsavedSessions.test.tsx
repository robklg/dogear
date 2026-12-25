import { screen, waitFor, within } from "@testing-library/preact";
import { expect, test } from "vitest";

import {
  deviceOfBookworm,
  enter,
  heading,
  press,
  pressWithFocus,
  stopReading,
  valueOf,
  type Device,
  type OpenApp,
} from "../test/app";

const minutes = 60_000;
const summaryLabel = "Say in your own words what happened.";
const summary = "A fox outwits a crow.";
const question = "Discard this reading session? Its time, summary and unsent photos are gone for good.";

async function readAndHandIn({ clock }: Device): Promise<void> {
  press("Start reading The Fox and the Crow");
  await heading("You are reading");
  clock.advance(20 * minutes);
  await stopReading();
  enter(summaryLabel, summary);
  press("Hand in");
  await heading("Well done!");
}

function list(): HTMLElement | null {
  return screen.queryByRole("region", { name: "Not saved yet" });
}

/** The books screen of a device on which the core server refused a reading session. */
async function booksAfterRefusal(): Promise<Device & OpenApp> {
  const made = await deviceOfBookworm();
  made.server.rejectNext("start", "reading_session_conflict");
  await readAndHandIn(made);
  press("Done");
  await heading("Books");
  await waitFor(() => {
    expect(list()).not.toBeNull();
  });
  return made;
}

test("SCREEN-027 a reading session that the core server saves is not listed", async () => {
  const made = await deviceOfBookworm();
  await readAndHandIn(made);
  press("Done");
  await heading("Books");

  expect(list()).toBeNull();
});

test("SCREEN-027 a reading session that waits is listed with its book, time, summary and reason, also after a reload", async () => {
  const made = await deviceOfBookworm();
  made.server.leaveUnanswered("00000000-0000-4000-8000-000000000001");
  await readAndHandIn(made);
  press("Done");
  await heading("Books");
  made.close();
  await made.open();
  await heading("Books");

  await waitFor(() => {
    expect(list()).not.toBeNull();
  });
  const text = list()?.textContent;
  expect(text).toContain("The Fox and the Crow");
  expect(text).toContain("You read for 20 minutes.");
  expect(text).toContain(summary);
  expect(text).toContain("The app cannot reach its server. It keeps trying.");
  // Nothing is wrong with the work, so there is nothing to decide.
  expect(within(list() ?? document.body).queryAllByRole("button")).toEqual([]);
});

test("SCREEN-027 a refused reading session is sent again on demand", async () => {
  const { server } = await booksAfterRefusal();

  press("Try again");

  await waitFor(() => {
    expect(server.received.map(({ kind }) => kind)).toEqual(["start", "stop", "summary"]);
  });
  expect(list()).toBeNull();
});

test("SCREEN-027 a reading session is discarded only after the warning, which takes the focus", async () => {
  await booksAfterRefusal();

  press("Discard");
  await waitFor(() => {
    expect(document.activeElement?.textContent).toBe(question);
  });
  press("Keep it");
  await waitFor(() => {
    expect(list()?.textContent).not.toContain(question);
  });
  expect(list()).not.toBeNull();

  press("Discard");
  pressWithFocus(await screen.findByRole("button", { name: "Yes, discard it" }));

  await waitFor(() => {
    expect(list()).toBeNull();
  });
  expect(document.activeElement).toBe(await heading("Books"));
});

test("SCREEN-027 a refused summary of an earlier reading session can be changed and handed in", async () => {
  const made = await deviceOfBookworm();
  const { server, logic } = made;
  server.goDown();
  await readAndHandIn(made);
  press("Done");
  await heading("Books");
  press("Start reading The Fox and the Crow");
  await heading("Where you are");
  press("Start reading The Fox and the Crow");
  await heading("You are reading");
  server.comeUp();
  server.rejectNext("summary", "summary_too_long");
  await logic.wake();
  await stopReading();
  enter(summaryLabel, "The crow learns.");
  press("Hand in");
  await heading("Well done!");
  press("Done");
  await heading("Books");

  press("Change your summary");
  await heading("What did you read?");
  expect(valueOf(summaryLabel)).toBe(summary);
  enter(summaryLabel, "A fox wins.");
  press("Hand in");
  await heading("Well done!");

  await waitFor(() => {
    expect(server.received.at(-1)).toMatchObject({ kind: "summary", content: { text: "A fox wins." } });
  });
});

test("SCREEN-027 a household that lost its books still lists what is not saved", async () => {
  const made = await deviceOfBookworm();
  made.server.leaveUnanswered("00000000-0000-4000-8000-000000000001");
  await readAndHandIn(made);
  press("Done");
  await heading("Books");
  made.close();
  made.server.loseBooks();
  await made.open();

  await screen.findByRole("button", { name: "Add your book" });
  await waitFor(() => {
    expect(list()?.textContent).toContain(summary);
  });
});
