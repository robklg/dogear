// The colours of the further themes in the built app, where the build has rewritten the stylesheets.
// Each card of the themes screen stands in the colours of its own theme.
import { expect } from "@playwright/test";

import { expectScreen, link, signIn, test } from "./app";

// The name of each further theme with its paper.
const papers = [
  ["Meadow", "rgb(241, 248, 234)"],
  ["Deep sea", "rgb(6, 42, 58)"],
  ["Strawberry", "rgb(255, 241, 243)"],
  ["Campfire", "rgb(42, 20, 16)"],
  ["Treasure map", "rgb(246, 232, 198)"],
  ["Northern lights", "rgb(23, 18, 58)"],
] as const;

for (const colorScheme of ["light", "dark"] as const) {
  test.describe(`on a ${colorScheme} device`, () => {
    test.use({ colorScheme });

    test("SCREEN-083 SCREEN-054 the themes screen shows each further theme on its own paper", async ({ page }) => {
      await page.goto("/");
      await signIn(page);
      await link(page, "Your account").click();
      await link(page, "Get more colours").click();
      await expectScreen(page, "Colours");

      for (const [name, paper] of papers) {
        await expect(page.getByRole("article", { name, exact: true })).toHaveCSS("background-color", paper);
      }
    });
  });
}
