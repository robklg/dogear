// The stylesheet as the build writes it. The other tests read the sources, and a build rewrites selectors.
import { readdirSync, readFileSync } from "node:fs";
import { fileURLToPath } from "node:url";
import { chromium } from "@playwright/test";
import { build, type Rolldown } from "vite";
import { beforeAll, expect, test } from "vitest";

// Through a function, so that the build of the test leaves the path as it is.
const here = (path: string): string => fileURLToPath(new URL(path, import.meta.url));
const directory = here("./themes/");
const themes = readdirSync(directory)
  .filter((name) => name.endsWith(".css") && name !== "index.css")
  .map((name) => {
    const source = readFileSync(`${directory}${name}`, "utf8");
    return { theme: name.slice(0, -".css".length), paper: /--paper:\s*(#[0-9a-f]{6})/.exec(source)?.[1] };
  });

interface Rule {
  readonly selector: string;
  readonly body: string;
}

/** The rules of the built stylesheet, each selector without quotes and spaces. */
let rules: readonly Rule[] = [];
let stylesheet = "";

beforeAll(async () => {
  const built = await build({
    root: here("../"),
    logLevel: "silent",
    build: { write: false },
  });
  const { output } = built as Rolldown.RolldownOutput;
  const css = output.flatMap((file) =>
    file.type === "asset" && file.fileName.endsWith(".css") ? [String(file.source)] : [],
  );
  stylesheet = css.join("");
  rules = [...stylesheet.matchAll(/([^{}]+)\{([^{}]*)\}/g)].map(([, selector = "", body = ""]) => ({
    selector: selector.replaceAll(/["\s]/g, ""),
    body,
  }));
}, 30_000);

test("SCREEN-054 SCREEN-008 the build keeps the rule of each further theme, which stands aside for the reading screen", () => {
  expect(themes.length).toBeGreaterThan(1);
  for (const { theme, paper } of themes) {
    const rule = rules.find(
      ({ selector }) => selector === `[data-theme=${theme}]:not(:has(#app>main[data-theme=dark]))`,
    );

    expect(rule?.body, theme).toContain(`--paper:${String(paper)}`);
  }
});

test("SCREEN-054 the build gives the default tokens no weight over a further theme", () => {
  const tokens = rules.filter(({ body }) => body.includes("--paper:")).map(({ selector }) => selector);

  expect(tokens).toContain(":root,[data-theme]");
  // A `:has` in the list of the tokens would give the whole list its weight.
  expect(tokens.filter((selector) => selector.includes(":has(") && !selector.startsWith("[data-theme="))).toEqual([]);
});

/** A colour of a source stylesheet, as a browser computes it. */
function computed(hex: string | undefined): string {
  const channels = [1, 3, 5].map((at) => Number.parseInt(hex?.slice(at, at + 2) ?? "", 16));
  return `rgb(${channels.join(", ")})`;
}

// The selectors can all be there while another rule outweighs them, so a browser computes the cascade. A flow test runs
// no code in the page, and no account of a flow test owns a further theme.
test.each(["light", "dark"] as const)(
  "SCREEN-054 SCREEN-008 SCREEN-083 a browser gives each further theme its paper on a %s device",
  async (colorScheme) => {
    // The paper of the reading screen is that of the dark theme.
    const tokens = readFileSync(here("./app.css"), "utf8");
    const darkPaper = computed(/--paper:\s*light-dark\(#[0-9a-f]{6},\s*(#[0-9a-f]{6})\)/.exec(tokens)?.[1]);
    const browser = await chromium.launch();
    try {
      const page = await browser.newPage({ colorScheme });
      await page.setContent(`<style>${stylesheet}</style><div id="app"><main></main></div><section></section>`);

      for (const [index, { theme, paper }] of themes.entries()) {
        const other = themes[(index + 1) % themes.length];
        const papers = await page.evaluate(
          ([ofPage, ofSection]) => {
            const paperOf = (selector: string): string => {
              const element = document.querySelector(selector);
              return element === null ? "" : getComputedStyle(element).backgroundColor;
            };
            const main = document.querySelector("main");
            document.documentElement.dataset["theme"] = ofPage;
            document.querySelector("section")?.setAttribute("data-theme", ofSection);
            main?.removeAttribute("data-theme");
            const shown = { page: paperOf("body"), section: paperOf("section") };
            // As the reading screen marks itself.
            main?.setAttribute("data-theme", "dark");
            return { ...shown, behindReading: paperOf("body") };
          },
          [theme, other?.theme ?? ""] as const,
        );

        expect(papers, theme).toEqual({
          page: computed(paper),
          section: computed(other?.paper),
          behindReading: darkPaper,
        });
      }
    } finally {
      await browser.close();
    }
  },
  30_000,
);
