import { screen, waitFor } from "@testing-library/preact";
import { expect, test } from "vitest";

import { pagePhoto, PASSWORD, settled } from "../test/fakes";
import {
  bookworm,
  deviceOfBookworm,
  enter,
  heading,
  press,
  said,
  stopReading,
  type Device,
  type OpenApp,
} from "../test/app";

const minutes = 60_000;
const ran = "The timer ran for 1 hour and 40 minutes. That is long for these pages. Did you read for about 1 minute?";

/** Read for so many minutes, photograph a page if asked, and hand in. */
async function handedIn(read: number, { photographed = true } = {}): Promise<Device & OpenApp> {
  const made = await deviceOfBookworm();
  made.server.withholdAssessments();
  press("Start reading The Fox and the Crow");
  await heading("You are reading");
  made.clock.advance(read * minutes);
  if (photographed) {
    press("Stop reading");
    await heading("Show your pages");
    made.logic.scanning.add(pagePhoto());
    await settled();
    press("Done");
    await heading("What did you read?");
  } else {
    await stopReading();
  }
  enter("Say in your own words what happened.", "A fox outwits a crow.");
  press("Hand in");
  await heading("Well done!");
  await settled();
  return made;
}

async function shows(text: string): Promise<void> {
  await waitFor(() => {
    expect(screen.getByRole("main").textContent).toContain(text);
  });
}

const changes = (): HTMLElement | null => screen.queryByRole("button", { name: "Change your reading time" });

async function toBook({ close, open }: Device & OpenApp): Promise<void> {
  close();
  await open();
  press("Done");
  await heading("Books");
  press("Open The Fox and the Crow");
  await heading("Where you are");
}

test("SCREEN-040 the reader makes the time shorter", async () => {
  await handedIn(20);
  await shows("You read 1 page for 20 minutes.");

  press("Change your reading time");
  enter("Minutes you read", "12");
  press("Save");

  await shows("You read 1 page for 12 minutes.");
  expect(screen.queryByRole("dialog")).toBeNull();
});

test.each(["", "0", "21", "ten"])("SCREEN-040 %j is refused in the panel", async (value) => {
  await handedIn(20);

  press("Change your reading time");
  enter("Minutes you read", value);
  press("Save");

  await waitFor(() => {
    expect(said().alerts).toEqual(["Type a whole number from 1 to 20."]);
  });
  press("Cancel");
  await shows("You read 1 page for 20 minutes.");
});

test("SCREEN-040 a time that is changed on another device replaces the one stated here", async () => {
  const { server, logic } = await handedIn(100);
  await shows(ran);
  press("The timer is right");
  await settled();
  const session = logic.reading.session.value;
  const id = session.kind === "none" ? "" : session.id;

  await server.stateReadingTime(id, { minutes: 15 });
  logic.quiz.lookAgain();

  await shows("You read 1 page for 15 minutes.");
});

test("SCREEN-041 nothing is asked while a photo is still being read", async () => {
  const { server, clock, logic } = await deviceOfBookworm();
  server.withholdAssessments();
  press("Start reading The Fox and the Crow");
  await heading("You are reading");
  clock.advance(100 * minutes);
  press("Stop reading");
  await heading("Show your pages");
  server.goDown();
  logic.scanning.add(pagePhoto());
  await settled();
  // The photo waits for its retry, and the core server answers everything else.
  server.comeUp();
  press("Done");
  await heading("What did you read?");
  enter("Say in your own words what happened.", "A fox outwits a crow.");
  press("Hand in");
  await heading("Well done!");
  await shows("You earned 10 points.");

  const text = screen.getByRole("main").textContent;
  // The words are still to come, so the long timer earns the fewest stars until they do.
  expect(text).not.toContain("Did you read");
});

test("DEVICE-014 a stated time waits out a sign-out, and is sent when its account is back", async () => {
  const { server, logic } = await handedIn(20);
  const session = logic.reading.session.value;
  const id = session.kind === "none" ? "" : session.id;
  server.leaveUnanswered(id);
  press("Change your reading time");
  enter("Minutes you read", "12");
  press("Save");
  await settled();

  await logic.signOut.signOut();
  await heading("Sign in");
  expect(logic.reading.unsentTimes.value).toEqual([]);

  enter("Name", bookworm.name);
  enter("Password", PASSWORD);
  press("Sign in");
  await heading("Well done!");

  expect(logic.reading.unsentTimes.value).toEqual([{ readingSessionId: id, minutes: 12 }]);
  await shows("You read 1 page for 12 minutes.");
});

test("DEVICE-014 a time that is stated during an outage survives a reload and is sent", async () => {
  const device = await handedIn(20);
  const { server, open, close } = device;
  server.goDown();
  press("Change your reading time");
  enter("Minutes you read", "12");
  press("Save");
  await shows("You read 1 page for 12 minutes.");
  close();

  const again = await open();
  await heading("Well done!");
  await shows("for 12 minutes.");
  server.comeUp();
  await again.logic.wake();
  await settled();

  const session = again.logic.reading.session.value;
  const id = session.kind === "none" ? "" : session.id;
  expect(await server.getReadingSession(id)).toMatchObject({ data: { readingTime: { minutes: 12 } } });
  expect(again.logic.reading.unsentTimes.value).toEqual([]);
});

test("SCREEN-040 the focus returns to the button, and after an answer to the heading", async () => {
  await handedIn(100);
  await shows(ran);
  const opener = screen.getByRole("button", { name: "Change the time" });
  // A click of the test moves no focus, as a key press on the button would.
  opener.focus();
  press("Change the time");
  expect(document.activeElement).toBe(screen.getByLabelText("Minutes you read"));
  press("Cancel");
  await waitFor(() => {
    expect(document.activeElement).toBe(opener);
  });

  press("The timer is right");

  expect(document.activeElement).toBe(screen.getByRole("heading", { level: 1 }));
});

test("SCREEN-040 a reading time under a minute cannot be changed", async () => {
  await handedIn(0.5, { photographed: false });

  expect(changes()).toBeNull();
});

test.each([
  ["Yes, 1 minute", "You read 1 page for 1 minute."],
  ["The timer is right", "You read 1 page for 1 hour and 40 minutes."],
])("SCREEN-041 a long timer is asked about, and %j answers it", async (answer, line) => {
  await handedIn(100);
  await shows(ran);
  const region = screen.getByRole("region", { name: "Your reading time" });
  expect(region.getAttribute("aria-live")).toBe("polite");
  expect(region.textContent).toBe(ran);
  expect(changes()).toBeNull();

  press(answer);

  await shows(line);
  expect(screen.getByRole("main").textContent).not.toContain("Did you read");
  expect(changes()).not.toBeNull();
});

test("SCREEN-041 the reader can type another time in place of the offered one", async () => {
  await handedIn(100);
  await shows(ran);

  press("Change the time");
  enter("Minutes you read", "45");
  press("Save");

  await shows("You read 1 page for 45 minutes.");
  expect(screen.getByRole("main").textContent).not.toContain("Did you read");
});

test("SCREEN-041 without an answer, Done works and the question waits at the book", async () => {
  const device = await handedIn(100);
  await shows(ran);

  await toBook(device);

  await shows(ran);
  press("The timer is right");
  await shows("You read for 1 hour and 40 minutes.");
});
