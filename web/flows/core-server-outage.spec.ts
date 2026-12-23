import { expect } from "@playwright/test";

import { addBook, button, expectScore, expectScreen, field, signIn, status, test } from "./app";

const book = "The Tortoise and the Hare";
const summaryLabel = "Say in your own words what happened.";
const summary = "A hare naps during a race, and a tortoise that keeps walking wins it.";
const unsent = "The app cannot reach its server. Your reading is safe on this device, and the app keeps trying.";
const coreServer = "**/api/**";

test("DEVICE-001 DEVICE-003 a reload and an outage of the core server lose no reading time, no draft and no write", async ({
  page,
}) => {
  // The clock of the page, so that ten minutes of reading take no ten minutes.
  await page.clock.install();
  await page.goto("/");
  await signIn(page);
  await addBook(page, book, "32");
  await button(page, `Start reading ${book}`).click();
  await expectScreen(page, "You are reading");
  const readingTime = page.getByRole("timer", { name: "Reading time" });
  await page.clock.fastForward("10:00");
  await expect(readingTime).toHaveText(/^10:\d\d$/);

  await page.reload();
  await expectScreen(page, "You are reading");
  await expect(readingTime).toHaveText(/^10:\d\d$/);

  // The core server goes away: its requests fail, and the page still loads.
  await page.route(coreServer, (route) => route.abort());
  await button(page, "Stop reading").click();
  await expectScreen(page, "Show your pages");
  await button(page, "Skip").click();
  await expectScreen(page, "What did you read?");
  await expect(status(page, unsent)).toBeVisible();
  await field(page, summaryLabel).fill(summary);

  // The stop of the reading session waits on the device, and the reload does not lose it.
  await page.reload();
  await expectScreen(page, "What did you read?");
  await expect(field(page, summaryLabel)).toHaveValue(summary);
  await expect(status(page, unsent)).toBeVisible();

  await button(page, "Hand in").click();
  await expectScreen(page, "Well done!");
  await expect(status(page, unsent)).toBeVisible();

  // The core server returns. The score tells that it has the stop and the summary.
  await page.unroute(coreServer);
  await expectScore(page);
  await expect(status(page, unsent)).toBeHidden();
});
