import { expect, type Page } from "@playwright/test";

import { addBook, button, expectScreen, signIn, startReading, test } from "./app";

// A phone with a small window, and the camera that Chromium fakes.
test.use({
  viewport: { width: 375, height: 667 },
  launchOptions: { args: ["--use-fake-device-for-media-stream", "--use-fake-ui-for-media-stream"] },
});

const READ = /^Photo 1: .*words\.$/;

function thumbnails(page: Page) {
  return page.getByRole("list", { name: "Your photos" }).getByRole("button");
}

/** The picture of the thumbnail, which the accessibility tree leaves out as decorative. */
function picture(page: Page) {
  return thumbnails(page).getByRole("presentation");
}

async function widthOfPicture(page: Page): Promise<number> {
  await expect(picture(page)).toHaveJSProperty("complete", true);
  let width = 0;
  await expect
    .poll(async () => {
      const handle = await picture(page).elementHandle();
      const property = await handle.getProperty("naturalWidth");
      width = Number(await property.jsonValue());
      return width;
    })
    .toBeGreaterThan(0);
  return width;
}

test("SCAN-051 SCAN-052 a reader reads a part of a photo only", async ({ page }) => {
  await page.goto("/");
  await signIn(page);
  await addBook(page, "The Hare and the Tortoise", "24");
  await startReading(page, "The Hare and the Tortoise");
  await button(page, "Stop reading").click();
  await expectScreen(page, "Show your pages");
  await expect(button(page, "Take photo")).not.toHaveAttribute("aria-disabled", "true");
  await button(page, "Take photo").click();
  await expect(thumbnails(page)).toHaveAccessibleName(READ);
  const before = await widthOfPicture(page);

  await thumbnails(page).click();
  await button(page, "Select a part").click();
  // Onto the other corner: the region stops at the smallest that it can be.
  await button(page, "Bottom right corner").dragTo(button(page, "Top left corner"));
  await button(page, "Use this part").click();

  await expect(thumbnails(page)).toHaveCount(1);
  await expect(thumbnails(page)).toHaveAccessibleName(READ);
  await expect(thumbnails(page)).toBeFocused();
  await expect.poll(async () => widthOfPicture(page)).toBeLessThan(before);

  await page.reload();
  await expectScreen(page, "Show your pages");
  await expect(thumbnails(page)).toHaveAccessibleName(READ);
  await expect.poll(async () => widthOfPicture(page)).toBeLessThan(before);
});
