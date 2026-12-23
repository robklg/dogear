import { screen, waitFor } from "@testing-library/preact";
import { expect, test } from "vitest";

import {
  deviceOfBookworm,
  enter,
  heading,
  press,
  said,
  stopReading,
  submitIsHandled,
  valueOf,
  type Device,
  type OpenApp,
} from "../test/app";

const minutes = 60_000;
const summaryLabel = "Say in your own words what happened.";

/** A device on which bookworm has read for twenty minutes and stopped. */
async function deviceAfterReading(): Promise<Device & OpenApp> {
  const made = await deviceOfBookworm();
  press("Start reading The Fox and the Crow");
  await heading("You are reading");
  made.clock.advance(20 * minutes);
  await stopReading();
  return made;
}

test("SCREEN-007 the summary screen shows a plain cover with the title of a book that has no cover", async () => {
  await deviceAfterReading();

  expect(screen.getByRole("main").querySelector(".cover-title")?.textContent).toBe("The Fox and the Crow");
});

test("the summary screen names the book and tells the reading time in words", async () => {
  await deviceAfterReading();

  const text = screen.getByRole("main").textContent;
  expect(text).toContain("The Fox and the Crow");
  expect(text).toContain("You read for 20 minutes.");
});

test("the summary screen says less than a minute for a reading time under a minute", async () => {
  const { clock } = await deviceOfBookworm();
  press("Start reading The Fox and the Crow");
  await heading("You are reading");
  clock.advance(30_000);
  await stopReading();

  expect(screen.getByRole("main").textContent).toContain("You read for less than a minute.");
});

test("the question of the summary has a hint that describes the field", async () => {
  await deviceAfterReading();

  expect(screen.getByLabelText(summaryLabel).getAttribute("aria-describedby")).toBeTruthy();
  const field = screen.getByRole("textbox", { description: "Who was in it? What happened?" });
  expect(field).toBe(screen.getByLabelText(summaryLabel));
  // Under the question, above the text area that grows, so the hint stays in view.
  expect(Array.from(field.parentElement?.children ?? []).map((element) => element.tagName)).toEqual([
    "LABEL",
    "P",
    "TEXTAREA",
  ]);
});

test("what a reader types is the draft of the summary", async () => {
  const { logic } = await deviceAfterReading();

  enter(summaryLabel, "A fox outwits");

  expect(logic.reading.session.value).toMatchObject({ kind: "awaitingSummary", draft: "A fox outwits" });
});

test("DEVICE-001 the draft of a summary is in the text area again after a reload", async () => {
  const { open, close } = await deviceAfterReading();
  enter(summaryLabel, "A fox outwits");
  close();

  await open();

  await heading("What did you read?");
  expect(valueOf(summaryLabel)).toBe("A fox outwits");
});

test("a reader who hands in the summary sees it as submitted", async () => {
  const { server } = await deviceAfterReading();
  enter(summaryLabel, "A fox outwits a crow.");

  press("Hand in");

  await heading("Well done!");
  expect(screen.getByRole("main").textContent).toContain("A fox outwits a crow.");
  await waitFor(() => {
    expect(server.received.at(-1)).toMatchObject({ kind: "summary", content: { text: "A fox outwits a crow." } });
  });
});

test("the app handles the summary form, so the browser does not send it and load the page again", async () => {
  await deviceAfterReading();
  enter(summaryLabel, "A fox outwits a crow.");

  expect(submitIsHandled("What did you read?")).toBe(true);
  expect(await heading("Well done!")).toBeDefined();
});

test.each([
  ["blank", "  \n"],
  ["too long", "a".repeat(4_001)],
])("SCREEN-026 a summary that is %s is not handed in, by the button or by the Enter key", async (_name, text) => {
  await deviceAfterReading();
  enter(summaryLabel, text);

  const handIn = screen.getByRole("button", { name: "Hand in" });
  expect(handIn.getAttribute("aria-disabled")).toBe("true");
  handIn.click();
  expect(submitIsHandled("What did you read?")).toBe(true);

  expect(await heading("What did you read?")).toBeDefined();
  expect(valueOf(summaryLabel)).toBe(text);

  enter(summaryLabel, "A fox outwits a crow.");
  await waitFor(() => {
    expect(handIn.getAttribute("aria-disabled")).not.toBe("true");
  });
});

test("SCREEN-026 the room of the summary is counted down, and spoken once near and once past the limit", async () => {
  await deviceAfterReading();
  const main = screen.getByRole("main");
  enter(summaryLabel, "a".repeat(3_499));
  expect(main.textContent).not.toContain("characters");

  enter(summaryLabel, "a".repeat(3_880));
  await waitFor(() => {
    expect(main.textContent).toContain("120 characters left");
  });
  expect(said().statuses).toEqual(["Your summary is almost as long as it can be."]);

  enter(summaryLabel, "a".repeat(4_035));
  await waitFor(() => {
    expect(main.textContent).toContain("35 characters too many");
  });
  expect(said().statuses).toEqual(["Your summary is too long. Make it shorter."]);
});

test("SCREEN-004 a summary that the core server rejects comes back with its text and the message of the code", async () => {
  const { server } = await deviceAfterReading();
  server.rejectNext("summary", "summary_too_long");
  enter(summaryLabel, "A fox outwits a crow, at length.");

  press("Hand in");

  await waitFor(() => {
    expect(said().alerts).toEqual(["Your summary is too long. Make it shorter."]);
  });
  await heading("What did you read?");
  expect(valueOf(summaryLabel)).toBe("A fox outwits a crow, at length.");

  enter(summaryLabel, "A fox outwits a crow.");
  press("Hand in");
  await heading("Well done!");
  expect(said().alerts).toEqual([]);
});
