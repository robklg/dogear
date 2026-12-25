import { expect } from "@playwright/test";

import { addBook, button, expectScore, expectScreen, field, signIn, status, test } from "./app";

const book = "The Ant and the Grasshopper";
const summaryLabel = "Say in your own words what happened.";
const summary = "An ant stores food for the winter, and a grasshopper sings.";
const unsent = "The app cannot reach its server. Your reading is safe on this device, and the app keeps trying.";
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
// A photo that was read is named by its words.
const readPhoto = /^Photo 1: .*words\.$/;
const countedWords = /You read [1-9]\d* words\./;

test("DEVICE-001 DEVICE-003 a reload at each step of a reading session loses no time, no text and no write", async ({
  page,
}) => {
  // The clock of the page, so that ten minutes of reading take no ten minutes.
  await page.clock.install();
  await page.goto("/");
  await signIn(page);
  await addBook(page, book, "32");
  await button(page, `Start reading ${book}`).click();
  await expectScreen(page, "You are reading");
  await page.clock.fastForward("10:00");

  await page.reload();
  await expectScreen(page, "You are reading");
  await expect(page.getByRole("timer", { name: "Reading time" })).toHaveText(/^10:\d\d$/);

  await button(page, "Stop reading").click();
  await expectScreen(page, "Show your pages");
  await page.getByLabel("Choose a photo").setInputFiles(picture);
  const photo = page.getByRole("list", { name: "Your photos" }).getByRole("button");
  await expect(photo).toHaveAccessibleName(readPhoto);
  await page.reload();
  await expectScreen(page, "Show your pages");
  await expect(photo).toHaveAccessibleName(readPhoto);

  await button(page, "Done").click();
  await expectScreen(page, "What did you read?");
  await field(page, summaryLabel).fill(summary);
  await page.reload();
  await expectScreen(page, "What did you read?");
  await expect(field(page, summaryLabel)).toHaveValue(summary);

  // The core server goes away, and the reader hands in all the same.
  await page.route(coreServer, (route) => route.abort());
  await button(page, "Hand in").click();
  await expectScreen(page, "Well done!");
  await expect(status(page, unsent)).toBeVisible();
  await page.reload();
  await expectScreen(page, "Well done!");
  await expect(page.getByRole("main")).toContainText(summary);
  await expect(page.getByRole("main")).toContainText("You read 1 page for 10 minutes.");

  // The core server returns, and the page loads once more. The score tells that it has the summary.
  await page.unroute(coreServer);
  await page.reload();
  // Ten minutes with a photo: two stars, as points.
  await expectScore(page, 20);
  await expect(page.getByRole("main")).toContainText(countedWords);
  await expect(status(page, unsent)).toBeHidden();
  await button(page, "Done").click();
  await expectScreen(page, "Books");
  await page.reload();
  await expectScreen(page, "Books");
  await expect(page.getByRole("region", { name: "Not saved yet" })).toBeHidden();
});
