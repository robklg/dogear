import { readdirSync, readFileSync } from "node:fs";
import { describe, expect, test } from "vitest";

import { freeThemes, themes } from "./logic/themes";

const here = (path: string): URL => new URL(path, import.meta.url);
const read = (path: string): string => readFileSync(here(path), "utf8").replace(/\/\*[\s\S]*?\*\//g, "");

const app = read("./app.css");
const index = read("./themes/index.css");
const files = readdirSync(here("./themes/"))
  .filter((name) => name.endsWith(".css") && name !== "index.css")
  .map((name) => name.slice(0, -".css".length));
const further = themes.map(({ value }) => value).filter((theme) => !freeThemes.includes(theme));

const TOKENS = ["paper", "ink", "quiet", "line", "soft", "accent", "on-accent", "alert", "focus"] as const;
type Token = (typeof TOKENS)[number];
type Colours = Readonly<Record<Token, string>>;

/** The pairs of tools/review_flags.py: two tokens that meet on a screen, and the least contrast between them. */
const PAIRS: readonly (readonly [Token, Token, number])[] = [
  ["ink", "paper", 7],
  ["quiet", "paper", 7],
  ["alert", "paper", 7],
  ["ink", "soft", 7],
  ["quiet", "soft", 7],
  ["on-accent", "accent", 7],
  ["line", "paper", 3],
  ["focus", "paper", 3],
];

/** The relative luminance of a colour of six hex digits, as WCAG 2 defines it. */
function luminance(colour: string): number {
  const [red = 0, green = 0, blue = 0] = [1, 3, 5].map((at) => {
    const part = Number.parseInt(colour.slice(at, at + 2), 16) / 255;
    return part <= 0.04045 ? part / 12.92 : ((part + 0.055) / 1.055) ** 2.4;
  });
  return 0.2126 * red + 0.7152 * green + 0.0722 * blue;
}

function contrast(one: string, other: string): number {
  const [darker = 0, lighter = 0] = [luminance(one), luminance(other)].sort((a, b) => a - b);
  return (lighter + 0.05) / (darker + 0.05);
}

function tooLow(colours: Colours): string[] {
  return PAIRS.filter(([front, back, bound]) => contrast(colours[front], colours[back]) < bound).map(
    ([front, back]) => `${front} on ${back}`,
  );
}

/** The colours of the light or the dark theme, from the tokens of app.css. */
function ofApp(theme: "light" | "dark"): Colours {
  return Object.fromEntries(
    TOKENS.map((token) => {
      const found = new RegExp(`--${token}:\\s*light-dark\\((#[0-9a-f]{6}),\\s*(#[0-9a-f]{6})\\)`).exec(app);
      return [token, found?.[theme === "light" ? 1 : 2] ?? ""];
    }),
  ) as Colours;
}

interface Stylesheet {
  readonly selectors: readonly string[];
  readonly declarations: ReadonlyMap<string, string>;
}

function ofFile(theme: string): Stylesheet {
  const rules = [...read(`./themes/${theme}.css`).matchAll(/([^{}]+)\{([^{}]*)\}/g)];
  const declarations = (rules[0]?.[2] ?? "")
    .split(";")
    .map((line) => line.trim())
    .filter((line) => line !== "")
    .map((line): [string, string] => {
      const at = line.indexOf(":");
      return [line.slice(0, at).trim(), line.slice(at + 1).trim()];
    });
  return { selectors: rules.map((rule) => (rule[1] ?? "").trim()), declarations: new Map(declarations) };
}

function coloursOf({ declarations }: Stylesheet): Colours {
  return Object.fromEntries(TOKENS.map((token) => [token, declarations.get(`--${token}`) ?? ""])) as Colours;
}

test("SCREEN-086 the light and the dark theme keep the bounds of contrast", () => {
  expect(tooLow(ofApp("light"))).toEqual([]);
  expect(tooLow(ofApp("dark"))).toEqual([]);
});

test("SCREEN-086 the list of themes, their files and the imports name the same themes", () => {
  const imported = [...index.matchAll(/@import\s+"\.\/([\w-]+)\.css"/g)].map((found) => found[1]);

  expect([...files].sort()).toEqual([...further].sort());
  expect([...imported].sort()).toEqual([...further].sort());
});

describe.each(further)("SCREEN-086 the theme %s", (theme) => {
  test("keeps the bounds of contrast", () => {
    expect(tooLow(coloursOf(ofFile(theme)))).toEqual([]);
  });

  // The primary button and a chosen chip take the accent as their background, so their shape is as faint as it.
  test("shows its accent on the paper no less than the light theme does", () => {
    const light = ofApp("light");
    const { accent, paper } = coloursOf(ofFile(theme));

    expect(contrast(accent, paper)).toBeGreaterThanOrEqual(contrast(light.accent, light.paper));
  });

  test("is one rule that stands aside while the reading screen shows, with its scheme and nine colours", () => {
    const { selectors, declarations } = ofFile(theme);

    expect(selectors).toEqual([`[data-theme="${theme}"]:not(:has(#app > main[data-theme="dark"]))`]);
    expect([...declarations.keys()]).toEqual(["color-scheme", ...TOKENS.map((token) => `--${token}`)]);
    expect(declarations.get("color-scheme")).toMatch(/^(light|dark)$/);
    for (const colour of Object.values(coloursOf(ofFile(theme)))) {
      expect(colour).toMatch(/^#[0-9a-f]{6}$/);
    }
  });
});

// `:has` in the list would give each of its selectors the weight of `:has` in the built stylesheet, and the default
// tokens would then win over every further theme.
test("SCREEN-054 the tokens stand under the root and each theme, and under no other selector", () => {
  const selectors = [...app.matchAll(/([^{}]+)\{[^{}]*--paper:[^{}]*\}/g)].map((found) =>
    (found[1] ?? "").split(",").map((selector) => selector.trim()),
  );

  expect(selectors).toEqual([[":root", "[data-theme]"]]);
});
