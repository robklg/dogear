import { fireEvent, screen, waitFor } from "@testing-library/preact";
import { expect, test } from "vitest";

import {
  deviceOfBookworm,
  enter,
  heading,
  liveRegion,
  press,
  pressWithFocus,
  said,
  type Device,
  type OpenApp,
} from "../test/app";

const minutes = 60_000;
const bookUnknown = "The app does not know this book, so your reading session is not saved.";
const readingSessionUnknown = "The app could not find your reading session, so it is not saved.";

/** A device on which the core server rejected the start of a reading session. */
async function deviceAfterRejectedStart(): Promise<Device & OpenApp> {
  const made = await deviceOfBookworm();
  made.server.rejectNext("start", "book_unknown");
  press("Start reading The Fox and the Crow");
  await waitFor(() => {
    expect(said().alerts).toEqual([bookUnknown]);
  });
  return made;
}

/**
 * A device on which a reader read and submitted during an outage, after which
 * the core server rejected the start, and with it the stop and the summary.
 */
async function deviceAfterThreeRejections(): Promise<Device & OpenApp> {
  const made = await deviceOfBookworm();
  made.server.goDown();
  press("Start reading The Fox and the Crow");
  await heading("You are reading");
  made.clock.advance(20 * minutes);
  press("Stop reading");
  await heading("What did you read?");
  enter("Say in your own words what happened.", "A fox outwits a crow.");
  press("Hand in");
  await heading("Well done!");
  made.server.comeUp();
  made.server.rejectNext("start", "book_unknown");
  await made.logic.wake();
  await waitFor(() => {
    expect(said().alerts).toEqual([bookUnknown, readingSessionUnknown, readingSessionUnknown]);
  });
  return made;
}

function dismissButton(message: string): HTMLElement[] {
  return screen.getAllByRole("button", { name: "OK", description: message });
}

test("the messages about reading sessions have one place, which stays in the page when the screen changes", async () => {
  await deviceOfBookworm();
  const messages = screen.getByRole("region", { name: "Messages" });

  press("Start reading The Fox and the Crow");
  await heading("You are reading");

  expect(screen.getByRole("region", { name: "Messages" })).toBe(messages);
});

test("SCREEN-004 a rejected start brings the reader back to the books, with the message of its code until the reader dismisses it", async () => {
  await deviceAfterRejectedStart();
  expect(await heading("Books")).toBeDefined();

  press("OK");

  await waitFor(() => {
    expect(said().alerts).toEqual([]);
  });
  expect(await heading("Books")).toBeDefined();
});

test("the focus goes to the heading of the screen when a reader dismisses a rejection", async () => {
  await deviceAfterRejectedStart();
  const books = await heading("Books");

  pressWithFocus(screen.getByRole("button", { name: "OK" }));

  await waitFor(() => {
    expect(said().alerts).toEqual([]);
  });
  expect(document.activeElement).toBe(books);
});

test("a rejection that a reader has not dismissed is not told again when the screen changes", async () => {
  await deviceAfterRejectedStart();
  await heading("Books");
  const alert = liveRegion("alert", bookUnknown);

  press("Start reading The Fox and the Crow");
  await heading("You are reading");

  expect(alert).toBeDefined();
  expect(liveRegion("alert", bookUnknown)).toBe(alert);
});

test("each button that dismisses a rejection is described by the message of that rejection", async () => {
  await deviceAfterThreeRejections();

  expect(dismissButton(bookUnknown)).toHaveLength(1);
  expect(dismissButton(readingSessionUnknown)).toHaveLength(2);
});

test("a rejection that is dismissed leaves the other rejections as they are, so they are not told again", async () => {
  await deviceAfterThreeRejections();
  const [, stop, summary] = screen.getAllByRole("alert").filter((alert) => alert.textContent !== "");

  dismissButton(bookUnknown).forEach((button) => {
    fireEvent.click(button);
  });

  await waitFor(() => {
    expect(said().alerts).toEqual([readingSessionUnknown, readingSessionUnknown]);
  });
  expect(screen.getAllByRole("alert").filter((alert) => alert.textContent !== "")).toEqual([stop, summary]);
});
