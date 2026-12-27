// The browser app as a flow test meets it: by the roles and labels that a
// person and assistive technology find, in English.
import { AxeBuilder } from "@axe-core/playwright";
import { expect, test as base, type Locator, type Page } from "@playwright/test";

import { account } from "./stack";

// The level A and AA success criteria of WCAG 2.0, 2.1 and 2.2.
const WCAG_A_AND_AA = ["wcag2a", "wcag2aa", "wcag21a", "wcag21aa", "wcag22aa"];
// The assessment worker answers some seconds after the summary.
const ASSESSMENT_MILLISECONDS = 30_000;
// How src/main.tsx starts the line that it writes to the console for a fault.
const RECORDED_FAULT = "Dogear fault";

/**
 * A flow test. Its page fails the test when the app met a fault on the way:
 * an error that no code handled, or a fault that the app recorded.
 */
export const test = base.extend({
  page: async ({ page }, use) => {
    const faults: string[] = [];
    page.on("pageerror", (error) => {
      faults.push(`${error.name}: ${error.message}`);
    });
    page.on("console", (line) => {
      if (line.text().startsWith(RECORDED_FAULT)) {
        faults.push(line.text());
      }
    });
    await use(page);
    expect(faults, "faults that the app met during the flow").toEqual([]);
  },
});

/** The level-one heading of the screen with this name. */
function heading(page: Page, name: string): Locator {
  return page.getByRole("heading", { level: 1, name, exact: true });
}

export function button(page: Page, name: string): Locator {
  return page.getByRole("button", { name, exact: true });
}

export function link(page: Page, name: string): Locator {
  return page.getByRole("link", { name, exact: true });
}

export function field(page: Page, label: string): Locator {
  return page.getByLabel(label, { exact: true });
}

/** The live region that says this text. */
export function status(page: Page, text: string): Locator {
  return page.getByRole("status").filter({ hasText: text });
}

/** Expect the screen with this heading, and no violation of a WCAG rule on it. */
export async function expectScreen(page: Page, name: string): Promise<void> {
  await expect(heading(page, name)).toBeVisible();
  const { passes, violations } = await new AxeBuilder({ page }).withTags(WCAG_A_AND_AA).analyze();
  // A list of tags that selects no rule finds no violation either.
  expect(passes.length, "rules that the accessibility check ran and the page passed").toBeGreaterThan(0);
  // What a person needs to repair a violation: the rule, its advice and the elements that break it.
  const found = violations.map(({ id, help, nodes }) => ({
    rule: id,
    help,
    elements: nodes.map(({ html }) => html),
  }));
  expect(found).toEqual([]);
}

/** The score of a short reading session with a summary, unless the flow expects more dog-ears. */
export async function expectScore(page: Page, points = 15): Promise<void> {
  await expect(status(page, `You earned ${String(points)} dog-ears.`)).toBeVisible({ timeout: ASSESSMENT_MILLISECONDS });
}

export async function signIn(page: Page): Promise<void> {
  await field(page, "Name").fill(account.name);
  await field(page, "Password").fill(account.password);
  await button(page, "Sign in").click();
  // The flows share an account, so only the first sign-in meets the onboarding.
  const first = heading(page, "Which language should the app speak?");
  await expect(first.or(heading(page, "Books"))).toBeVisible();
  // The wait above has settled which of the two it is.
  if ((await first.count()) > 0) {
    await completeOnboarding(page);
  }
}

/** Keep each setting as it stands, and choose a goal. */
async function completeOnboarding(page: Page): Promise<void> {
  await expectScreen(page, "Which language should the app speak?");
  await button(page, "Next").click();
  await expectScreen(page, "Which languages do you read in?");
  await button(page, "Next").click();
  await expectScreen(page, "Which colours should the app have?");
  await button(page, "Next").click();
  await expectScreen(page, "What do you want to get better at?");
  // A click: the box shows the goal once the app has taken it.
  const goal = page.getByRole("checkbox", { name: "Understanding what I read", exact: true });
  await goal.click();
  await expect(goal).toBeChecked();
  await button(page, "Done").click();
  await expectScreen(page, "Books");
}

/** From the books to the screen of the book. */
export async function openBook(page: Page, title: string): Promise<void> {
  await button(page, `Open ${title}`).click();
  await expectScreen(page, title);
}

/** From the books to the screen of a book with an unfinished reading session. */
export async function openUnfinishedBook(page: Page, title: string): Promise<void> {
  await button(page, `Open ${title}, with an unfinished reading session`).click();
  await expectScreen(page, title);
  await expect(page.getByRole("heading", { level: 2, name: "Go on reading?", exact: true })).toBeVisible();
}

/** From the books to a running reading session of the book. */
export async function startReading(page: Page, title: string): Promise<void> {
  await openBook(page, title);
  await button(page, `Start reading ${title}`).click();
  await expectScreen(page, "You are reading");
}

/**
 * Adds a book. The flows share a household, so the books screen may be empty and invite the first book, or may offer the
 * books that an earlier flow added and a link to add another.
 */
export async function addBook(page: Page, title: string, pageCount: string): Promise<void> {
  await button(page, "Add your book").or(link(page, "Add a book")).click();
  await expectScreen(page, "Find your book");
  await link(page, "Type it in yourself").click();
  await expectScreen(page, "Check your book");
  await field(page, "Title").fill(title);
  await field(page, "Language").selectOption("English");
  await field(page, "Number of pages (you can skip this)").fill(pageCount);
  await button(page, "Add book").click();
  await expect(status(page, "The book is added.")).toBeVisible();
}
