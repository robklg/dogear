import { expect } from "@playwright/test";

import {
  addBook,
  button,
  expectScore,
  expectScreen,
  field,
  openUnfinishedBook,
  signIn,
  startReading,
  test,
} from "./app";

const book = "The Owl and the Lantern";
const summaryLabel = "Say in your own words what happened.";
const summary = "An owl carries a lantern through the wood at night.";
const coreServer = "**/api/**";
// A picture of one pixel. The page reader of the flows reads the same pages in any picture.
const picture = {
  name: "page.png",
  mimeType: "image/png",
  buffer: Buffer.from(
    "iVBORw0KGgoAAAANSUhEUgAAAAEAAAABCAYAAAAfFcSJAAAADUlEQVR42mNk+M9QDwADhgGAWjR9awAAAABJRU5ErkJggg==",
    "base64",
  ),
};

test("SCREEN-092 SCREEN-093 a reader pauses, reads on without a connection and from the book, and no pause counts", async ({
  page,
}) => {
  // The clock of the page, so that ten minutes of reading and an hour of pause take no time.
  // The flows share an account and a day, of which 30 minutes earn points. So this one hands in
  // ten minutes in all: only its first reading interval lets the clock advance.
  await page.clock.install();
  await page.goto("/");
  await signIn(page);
  await addBook(page, book, "32");
  await startReading(page, book);
  const readingTime = page.getByRole("timer", { name: "Reading time" });
  await page.clock.fastForward("10:00");
  await button(page, "Pause").click();
  await expectScreen(page, "Paused");
  await page.clock.fastForward("01:00:00");
  await expect(readingTime).toHaveText(/^10:\d\d$/);

  await page.route(coreServer, (route) => route.abort());
  await button(page, "Read on").click();
  await expectScreen(page, "You are reading");
  await page.reload();
  await expectScreen(page, "You are reading");
  await expect(readingTime).toHaveText(/^10:\d\d$/);
  await button(page, "Stop reading").click();
  await expectScreen(page, "Show your pages");

  // The core server returns, and the page loads once more.
  await page.unroute(coreServer);
  await page.reload();
  await expectScreen(page, "Show your pages");
  await page.getByLabel("Choose a photo").setInputFiles(picture);
  const photo = page.getByRole("list", { name: "Your photos" }).getByRole("button");
  await expect(photo).toHaveAccessibleName(/^Photo 1: .*words\.$/);
  await button(page, "Finish later").click();
  await expectScreen(page, "Books");

  await openUnfinishedBook(page, book);
  await button(page, "Read on").click();
  await expectScreen(page, "You are reading");
  await expect(readingTime).toHaveText(/^10:\d\d$/);
  await button(page, "Stop reading").click();
  await expectScreen(page, "Show your pages");
  await expect(photo).toHaveAccessibleName(/^Photo 1: .*words\.$/);
  await button(page, "Done").click();
  await expectScreen(page, "What did you read?");
  await field(page, summaryLabel).fill(summary);
  await button(page, "Hand in").click();
  await expectScreen(page, "Well done!");
  // Ten minutes and a summary: 20 for reading and 15.
  await expectScore(page, 35);
  await expect(page.getByRole("main")).toContainText("for 10 minutes.");
});
