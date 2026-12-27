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
  startReading,
  stopReading,
  type Device,
  type OpenApp,
} from "../test/app";

const minutes = 60_000;
const bookUnknown = "The server does not know this book.";
const savedBefore = "This reading session was saved before, in another way. The first one counts.";

/** A device on which the core server rejected the start of a reading session. */
async function deviceAfterRejectedStart(): Promise<Device & OpenApp> {
  const made = await deviceOfBookworm();
  made.server.rejectNext("start", "reading_session_conflict");
  await startReading();
  await waitFor(() => {
    expect(said().alerts).toEqual([savedBefore]);
  });
  return made;
}

/** A device on which the core server rejected two reading sessions, and a book that the reader finished between them. */
async function deviceAfterThreeRejections(): Promise<Device & OpenApp> {
  const made = await deviceAfterRejectedStart();
  made.clock.advance(20 * minutes);
  await stopReading();
  enter("Say in your own words what happened.", "A fox outwits a crow.");
  press("Hand in");
  await heading("Well done!");
  made.server.rejectNext("finish", "book_unknown");
  press("I finished this book");
  press("Yes, I finished it");
  // Out of the celebration, and then out of the submitted reading session.
  await heading("Great, you finished the book!");
  press("Done");
  await heading("Well done!");
  press("Done");
  await heading("Books");
  made.server.rejectNext("start", "reading_session_conflict");
  await startReading();
  await waitFor(() => {
    expect(said().alerts).toEqual([savedBefore, savedBefore, bookUnknown]);
  });
  return made;
}

function dismissButton(message: string): HTMLElement[] {
  return screen.getAllByRole("button", { name: "OK", description: message });
}

test("the messages about reading sessions have one place, which stays in the page when the screen changes", async () => {
  await deviceOfBookworm();
  const messages = screen.getByRole("region", { name: "Messages" });

  await startReading();

  expect(screen.getByRole("region", { name: "Messages" })).toBe(messages);
});

test("SCREEN-004 a rejected start is told until the reader dismisses it, and the reading session stays", async () => {
  const { logic } = await deviceAfterRejectedStart();
  expect(await heading("You are reading")).toBeDefined();

  press("OK");

  await waitFor(() => {
    expect(said().alerts).toEqual([]);
  });
  expect(await heading("You are reading")).toBeDefined();
  expect(logic.unsaved.sessions.value).toHaveLength(1);
});

test("the focus goes to the heading of the screen when a reader dismisses a rejection", async () => {
  await deviceAfterRejectedStart();
  const reading = await heading("You are reading");

  pressWithFocus(screen.getByRole("button", { name: "OK" }));

  await waitFor(() => {
    expect(said().alerts).toEqual([]);
  });
  expect(document.activeElement).toBe(reading);
});

test("a rejection that a reader has not dismissed is not told again when the screen changes", async () => {
  await deviceAfterRejectedStart();
  await heading("You are reading");
  const alert = liveRegion("alert", savedBefore);

  await stopReading();

  expect(alert).toBeDefined();
  expect(liveRegion("alert", savedBefore)).toBe(alert);
});

test("each button that dismisses a rejection is described by the message of that rejection", async () => {
  await deviceAfterThreeRejections();

  expect(dismissButton(bookUnknown)).toHaveLength(1);
  expect(dismissButton(savedBefore)).toHaveLength(2);
});

test("a rejection that is dismissed leaves the other rejections as they are, so they are not told again", async () => {
  await deviceAfterThreeRejections();
  const [, second, finish] = screen.getAllByRole("alert").filter((alert) => alert.textContent !== "");

  dismissButton(savedBefore)
    .slice(0, 1)
    .forEach((button) => {
      fireEvent.click(button);
    });

  await waitFor(() => {
    expect(said().alerts).toEqual([savedBefore, bookUnknown]);
  });
  const left = screen.getAllByRole("alert").filter((alert) => alert.textContent !== "");
  expect(left[0]).toBe(second);
  expect(left[1]).toBe(finish);
});
