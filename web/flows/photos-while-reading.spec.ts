import { expect, type Page } from "@playwright/test";

import { addBook, button, expectScreen, field, signIn, startReading, test } from "./app";

// A phone with a small window, and the camera that Chromium fakes.
test.use({
  viewport: { width: 375, height: 667 },
  launchOptions: { args: ["--use-fake-device-for-media-stream", "--use-fake-ui-for-media-stream"] },
});

const book = "The Badger and the Bridge";
const summaryLabel = "Say in your own words what happened.";

/** A photo can be taken once the picture has its first frame. */
async function takePhoto(page: Page): Promise<void> {
  await expect(button(page, "Take photo")).not.toHaveAttribute("aria-disabled", "true");
  await button(page, "Take photo").click();
}

test("SCAN-057 SCAN-058 SCAN-061 a reader photographs pages while reading, and the pause does not count", async ({
  page,
}) => {
  // The clock of the page, so that five minutes with the camera take no time. The flows share the 30 minutes of a
  // day that earn points, so this one hands in less than a minute.
  await page.clock.install();
  await page.goto("/");
  await signIn(page);
  await addBook(page, book, "24");
  await startReading(page, book);
  await page.clock.fastForward("00:20");

  await button(page, "Photograph pages").click();
  await expectScreen(page, "Photograph your pages");
  const picture = page.getByLabel("What the camera sees of your book");
  const row = page.getByRole("list", { name: "Your photos" }).getByRole("listitem");
  await takePhoto(page);
  await expect(row).toHaveCount(1);
  // The page reader of the flows reads page 1 in every picture.
  await expect(page.getByRole("paragraph").filter({ hasText: "Page 2 likely comes next." })).toBeVisible();
  await page.clock.fastForward("05:00");
  await takePhoto(page);
  await expect(row).toHaveCount(2);
  for (const inSight of [picture, row.first(), button(page, "Read on"), button(page, "Take photo")]) {
    await expect(inSight).toBeInViewport({ ratio: 1 });
  }

  await button(page, "Read on").click();
  await expectScreen(page, "You are reading");
  await expect(page.getByRole("timer", { name: "Reading time" })).toHaveText(/^0:[2-5]\d$/);
  await expect(button(page, "Photograph pages. Photos taken: 2.")).toHaveText("2");

  await button(page, "Stop reading").click();
  // Both photos show page 1, so the second one is the one that is used.
  const read = page.getByRole("list", { name: "Your photos" }).getByRole("button");
  await expect(read).toHaveCount(2);
  await expect(read.first()).toHaveAccessibleName("Photo 1: Page 1. Not used. You have a better photo of this.");
  await expect(read.last()).toHaveAccessibleName(/^Photo 2: .*words\.$/);
  await expectScreen(page, "Show your pages");
  await button(page, "Done").click();
  await expectScreen(page, "What did you read?");
  await field(page, summaryLabel).fill("A badger builds a bridge over the brook.");
  await button(page, "Hand in").click();
  await expectScreen(page, "Well done!");
});
