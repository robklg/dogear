import { expect } from "@playwright/test";

import {
  addBook,
  button,
  expectScore,
  expectScreen,
  field,
  openBook,
  openUnfinishedBook,
  signIn,
  startReading,
  test,
} from "./app";

const book = "The Tortoise and the Hare";
const summaryLabel = "Say in your own words what happened.";
const summary = "A hare sleeps, and a tortoise wins.";
// A picture of one pixel. The page reader of the flows reads the same pages in any picture.
const picture = {
  name: "page.png",
  mimeType: "image/png",
  buffer: Buffer.from(
    "iVBORw0KGgoAAAANSUhEUgAAAAEAAAABCAYAAAAfFcSJAAAADUlEQVR42mNk+M9QDwADhgGAWjR9awAAAABJRU5ErkJggg==",
    "base64",
  ),
};

test("SCREEN-029 SCREEN-030 a reader finishes later, on this device or another, or starts again", async ({
  page,
  browser,
}) => {
  await page.goto("/");
  await signIn(page);
  await addBook(page, book, "28");
  await startReading(page, book);
  await button(page, "Stop reading").click();
  await expectScreen(page, "Show your pages");
  await page.getByLabel("Choose a photo").setInputFiles(picture);
  const photo = page.getByRole("list", { name: "Your photos" }).getByRole("button");
  await expect(photo).toHaveAccessibleName(/^Photo 1: .*words\.$/);
  await button(page, "Done").click();
  await expectScreen(page, "What did you read?");
  await field(page, summaryLabel).fill(summary);

  // Everything is there after a reload.
  await button(page, "Finish later").click();
  await expectScreen(page, "Books");
  await page.reload();
  await openUnfinishedBook(page, book);
  await expect(page.getByRole("main")).toContainText(summary);
  await button(page, "Go on").click();
  await expectScreen(page, "What did you read?");
  await expect(field(page, summaryLabel)).toHaveValue(summary);
  await button(page, "Back").click();
  await expectScreen(page, "Show your pages");
  await expect(photo).toHaveAccessibleName(/^Photo 1: .*words\.$/);
  await button(page, "Done").click();
  await button(page, "Hand in").click();
  await expectScore(page);
  await button(page, "Done").click();
  await expectScreen(page, "Books");

  // The next one is deleted for a new one. The book opens where the reader left off.
  await openBook(page, book);
  await expect(page.getByRole("heading", { level: 2, name: "Last time", exact: true })).toBeVisible();
  await expect(page.getByRole("heading", { level: 2, name: "So far", exact: true })).toBeVisible();
  await button(page, `Start reading ${book}`).click();
  await button(page, "Stop reading").click();
  await expectScreen(page, "Show your pages");
  await button(page, "Finish later").click();
  await openUnfinishedBook(page, book);
  await button(page, "Start a new one").click();
  await expect(page.getByRole("main")).toContainText("This deletes the reading session you did not finish");
  await button(page, "Yes, delete it and start").click();
  await expectScreen(page, "You are reading");
  await button(page, "Stop reading").click();
  await expectScreen(page, "Show your pages");
  await button(page, "Finish later").click();
  await page.reload();
  await openUnfinishedBook(page, book);
  await expect(page.getByRole("main")).toContainText("You did not finish this reading session.");

  // Another device goes on with it, and the first one forgets it once it is handed in.
  const context = await browser.newContext();
  const other = await context.newPage();
  await other.goto("/");
  await signIn(other);
  await openUnfinishedBook(other, book);
  await button(other, "Go on").click();
  await expectScreen(other, "Show your pages");
  await button(other, "Skip").click();
  await field(other, summaryLabel).fill(summary);
  await button(other, "Hand in").click();
  await expectScore(other);
  await context.close();

  await page.reload();
  await expectScreen(page, book);
  await expect(button(page, `Start reading ${book}`)).toBeVisible();
  await button(page, "Back").click();
  await expectScreen(page, "Books");
  await expect(button(page, `Open ${book}`)).toBeVisible();
  await expect(page.getByRole("region", { name: "Not saved yet" })).toBeHidden();
});
