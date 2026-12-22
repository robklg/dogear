import { expect } from "@playwright/test";

import { addBook, button, expectScore, expectScreen, field, signIn, test } from "./app";

const book = "The Fox and the Crow";

test("FLOW-001 a reader signs in, adds a book, completes a reading session with a summary and sees its assessment", async ({
  page,
}) => {
  await page.goto("/");
  await expectScreen(page, "Sign in");
  await signIn(page);

  await expectScreen(page, "Books");
  await addBook(page, book, "48");
  await expectScreen(page, "Books");
  await button(page, `Start reading ${book}`).click();

  await expectScreen(page, "You are reading");
  await expect(page.getByRole("timer", { name: "Reading time" })).toBeVisible();
  await button(page, "Stop reading").click();

  await expectScreen(page, "Show your pages");
  await button(page, "Skip").click();

  await expectScreen(page, "What did you read?");
  await field(page, "Say in your own words what happened.").fill(
    "A fox flatters a crow until it sings, and the crow drops its cheese.",
  );
  await button(page, "Hand in").click();

  await expectScreen(page, "Well done!");
  await expectScore(page);
  await expectScreen(page, "Well done!");
});
