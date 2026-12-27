import { expect, type Page } from "@playwright/test";

import { addBook, button, expectScreen, signIn, startReading, test } from "./app";

// A phone with a small window, and the camera that Chromium fakes.
test.use({
  viewport: { width: 375, height: 667 },
  launchOptions: { args: ["--use-fake-device-for-media-stream", "--use-fake-ui-for-media-stream"] },
});

// 12rem.
const LEAST_HEIGHT = 192;

/** The live picture of the camera. */
function picture(page: Page) {
  return page.getByLabel("What the camera sees of your book");
}

async function atThePages(page: Page, book: string): Promise<void> {
  await page.goto("/");
  await signIn(page);
  await addBook(page, book, "24");
  await startReading(page, book);
  await button(page, "Stop reading").click();
  await expectScreen(page, "Show your pages");
}

/** A photo can be taken once the picture has its first frame. */
async function takePhoto(page: Page): Promise<void> {
  await expect(button(page, "Take photo")).not.toHaveAttribute("aria-disabled", "true");
  await button(page, "Take photo").click();
}

function thumbnails(page: Page) {
  return page.getByRole("list", { name: "Your photos" }).getByRole("button");
}

async function expectWholePictureAndWays(page: Page): Promise<void> {
  await expect(picture(page)).toHaveCSS("object-fit", "contain");
  await expect.poll(async () => (await picture(page).boundingBox())?.height ?? 0).toBeGreaterThanOrEqual(LEAST_HEIGHT);
  for (const inSight of [
    picture(page),
    button(page, "Take photo"),
    page.getByLabel("Choose a photo"),
    button(page, "Done").or(button(page, "Skip")),
  ]) {
    await expect(inSight).toBeInViewport({ ratio: 1 });
  }
}

test("SCAN-041 SCAN-011 SCAN-043 the camera shows the whole picture in one window, also after a close", async ({
  page,
}) => {
  await atThePages(page, "The Heron and the Fish");
  await expectWholePictureAndWays(page);

  await button(page, "Close camera").click();
  await expect(picture(page)).toHaveCount(0);
  await button(page, "Open the camera").click();
  await expectWholePictureAndWays(page);
  await takePhoto(page);

  await expect(thumbnails(page)).toHaveAccessibleName(/^Photo 1: .*words\.$/);
  await expectWholePictureAndWays(page);
});
