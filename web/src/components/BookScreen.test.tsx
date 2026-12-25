import { screen } from "@testing-library/preact";
import { afterEach, expect, test } from "vitest";

import { RETELLING } from "../mock/core-server";
import { locale } from "../messages";
import { deviceOfBookworm, heading, press, type Device, type OpenApp } from "../test/app";
import { pagePhoto, settled } from "../test/fakes";

afterEach(() => {
  locale.value = "en";
});

function main(): string {
  return screen.getByRole("main").textContent;
}

/** Bookworm read page 41 for twenty minutes, handed it in and is back at the books. */
async function readBefore(): Promise<Device & OpenApp> {
  const made = await deviceOfBookworm();
  // An open question would hold the retelling back.
  made.server.completeSummaries();
  press("Start reading The Fox and the Crow");
  await heading("You are reading");
  made.clock.advance(20 * 60_000);
  press("Stop reading");
  await heading("Show your pages");
  made.server.nextScanShows(41);
  made.logic.scanning.add(pagePhoto());
  await settled();
  made.logic.reading.markScanned(true);
  made.logic.reading.changeDraft("A fox outwits a crow.");
  made.logic.reading.submit();
  await settled();
  made.logic.view.showBooks();
  await heading("Books");
  await settled();
  return made;
}

test("SCREEN-035 the cover and the button open the book at its bookmark, and reading starts from there", async () => {
  await readBefore();
  for (const name of ["Open The Fox and the Crow", "Start reading The Fox and the Crow"]) {
    press(name);
    await heading("Where you are");
    expect(main()).toContain("You are at page 41 of 48.");
    expect(main()).toContain("Last time");
    expect(main()).toContain("You read for 20 minutes.");
    expect(main()).toContain(RETELLING);
    press("Back");
    await heading("Books");
  }

  press("Open The Fox and the Crow");
  await heading("Where you are");
  press("Start reading The Fox and the Crow");

  expect(await heading("You are reading")).toBeDefined();
});

test("SCREEN-036 the screen says that the retelling is being written, and offers to start reading", async () => {
  const made = await deviceOfBookworm();
  made.server.setRetellings("awaited");
  made.server.completeSummaries();
  press("Start reading The Fox and the Crow");
  await heading("You are reading");
  press("Stop reading");
  await heading("Show your pages");
  made.server.nextScanShows(41);
  made.logic.scanning.add(pagePhoto());
  await settled();
  made.logic.reading.markScanned(true);
  made.logic.reading.changeDraft("A fox outwits a crow.");
  made.logic.reading.submit();
  await settled();
  made.logic.view.showBooks();
  await heading("Books");
  await settled();

  press("Open The Fox and the Crow");
  await heading("Where you are");

  expect(main()).toContain("What happened is being written down.");
  press("Start reading The Fox and the Crow");
  expect(await heading("You are reading")).toBeDefined();
});
