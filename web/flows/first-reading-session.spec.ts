import { expect } from "@playwright/test";

import { addBook, button, expectScore, expectScreen, field, signIn, startReading, test } from "./app";

const book = "The Fox and the Crow";
// A picture of one pixel. The page reader of the flows reads the same pages in any picture.
const picture = {
  name: "page.png",
  mimeType: "image/png",
  buffer: Buffer.from(
    "iVBORw0KGgoAAAANSUhEUgAAAAEAAAABCAYAAAAfFcSJAAAADUlEQVR42mNk+M9QDwADhgGAWjR9awAAAABJRU5ErkJggg==",
    "base64",
  ),
};
// The right options of the questions that the assessment worker of the flows gives a reading session with the
// goal comprehension: three basic ones, then two inferential ones.
const answers = ["What it tells", "Those in the text", "In the pages", "For a reason in the text", "As the text shows"];

test("FLOW-001 a reader signs in, adds a book, reads, photographs a page, hands in a summary, answers the questions and sees the score", async ({
  page,
}) => {
  await page.goto("/");
  await expectScreen(page, "Sign in");
  await signIn(page);

  await expectScreen(page, "Books");
  await addBook(page, book, "48");
  await expectScreen(page, "Books");
  await startReading(page, book);

  await expect(page.getByRole("timer", { name: "Reading time" })).toBeVisible();
  await button(page, "Stop reading").click();

  await expectScreen(page, "Show your pages");
  await page.getByLabel("Choose a photo").setInputFiles(picture);
  await expect(page.getByRole("list", { name: "Your photos" }).getByRole("button")).toHaveAccessibleName(
    /^Photo 1: .*words\.$/,
  );
  await button(page, "Done").click();

  await expectScreen(page, "What did you read?");
  await field(page, "Say in your own words what happened.").fill(
    "A fox flatters a crow until it sings, and the crow drops its cheese.",
  );
  await button(page, "Hand in").click();

  await expectScreen(page, "Well done!");
  await expectScore(page);
  await button(page, "Answer the questions").click({ timeout: 30_000 });

  await expectScreen(page, "Questions");
  for (const answer of answers) {
    await button(page, answer).click();
    await button(page, "Next").click();
  }
  // 15 for the summary, 5 for the inferential questions and 5 for the right answers.
  await expectScore(page, 25);
});
