import { expect } from "@playwright/test";

import { addBook, button, expectScreen, signIn, test } from "./app";

const book = "The Lion and the Mouse";
// A picture of one pixel. The page reader of the flows reads the same pages in any picture.
const picture = {
  name: "page.png",
  mimeType: "image/png",
  buffer: Buffer.from(
    "iVBORw0KGgoAAAANSUhEUgAAAAEAAAABCAYAAAAfFcSJAAAADUlEQVR42mNk+M9QDwADhgGAWjR9awAAAABJRU5ErkJggg==",
    "base64",
  ),
};

test("DEVICE-005 a photographed page is still there after a reload", async ({ page }) => {
  await page.goto("/");
  await signIn(page);
  await addBook(page, book, "24");
  await button(page, `Start reading ${book}`).click();
  await expectScreen(page, "You are reading");
  await button(page, "Stop reading").click();
  await expectScreen(page, "Show your pages");

  await page.getByLabel("Choose a photo").setInputFiles(picture);
  const photo = page.getByRole("list", { name: "Your photos" }).getByRole("button");
  // A photo that was read is named by its words; one that waits or failed is not.
  await expect(photo).toHaveAccessibleName(/^Photo 1: .*words\.$/);

  await page.reload();
  await expectScreen(page, "Show your pages");
  await expect(photo).toHaveAccessibleName(/^Photo 1: .*words\.$/);
});
