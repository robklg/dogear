import { expect } from "@playwright/test";

import { addBook, button, expectScore, expectScreen, field, signIn, status, test } from "./app";

const book = "The Lion and the Mouse";
const summaryLabel = "Say in your own words what happened.";
const summary = "A mouse gnaws the net of the lion that once let it go.";
const offline = "The app cannot reach its server. You can still start reading.";
const unsent = "The app cannot reach its server. Your reading is safe on this device, and the app keeps trying.";

// The copy of the app on the device is what this test is about.
test.use({ serviceWorkers: "allow" });

test("SHELL-002 DEVICE-010 SCREEN-002 without a network the app opens, and a reading session starts and is sent later", async ({
  page,
  context,
}) => {
  await page.goto("/");
  await signIn(page);
  await addBook(page, book, "32");
  await expectScreen(page, "Books");
  // The copy is whole once the app opens from it.
  await expect.poll(async () => (await page.reload())?.fromServiceWorker()).toBe(true);
  await expectScreen(page, "Books");

  // The network goes away, and the app opens from the device: at its start and at the path of a screen.
  await context.setOffline(true);
  await page.goto("/account");
  await expectScreen(page, "Your account");
  await page.goto("/");
  await expectScreen(page, "Books");
  await expect(status(page, offline)).toBeVisible();
  await button(page, `Start reading ${book}`).click();
  await expectScreen(page, "You are reading");
  await button(page, "Stop reading").click();
  await expectScreen(page, "Show your pages");
  await button(page, "Skip").click();
  await expectScreen(page, "What did you read?");
  await field(page, summaryLabel).fill(summary);
  await button(page, "Hand in").click();
  await expectScreen(page, "Well done!");
  await page.reload();
  await expectScreen(page, "Well done!");
  await expect(status(page, unsent)).toBeVisible();

  // The network returns. The score tells that the core server has the whole reading session.
  await context.setOffline(false);
  await expectScore(page);
  await expect(status(page, unsent)).toBeHidden();
});
