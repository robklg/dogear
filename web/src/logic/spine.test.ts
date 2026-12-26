import { readFileSync } from "node:fs";
import { join } from "node:path";
import { describe, expect, test } from "vitest";

import { colourOfTitle, lookOf, mainColour, thicknessOf, type Colour } from "./spine";

type Ink = "dark" | "light";

/** The value of an ink in the stylesheet, which holds one value for both themes. */
function inkOfStylesheet(name: Ink): Colour {
  const stylesheet = readFileSync(join(import.meta.dirname, "../app.css"), "utf8");
  const found = new RegExp(`--spine-${name}-ink: light-dark\\(#([0-9a-f]{6}), #\\1\\)`).exec(stylesheet)?.[1];
  if (found === undefined) {
    throw new Error(`app.css holds no --spine-${name}-ink`);
  }
  const channel = (at: number): number => Number.parseInt(found.slice(at, at + 2), 16);
  return [channel(0), channel(2), channel(4)];
}

/** The relative luminance of WCAG. */
function luminance([red, green, blue]: Colour): number {
  const [r = 0, g = 0, b = 0] = [red, green, blue].map((value) => {
    const share = value / 255;
    return share <= 0.04045 ? share / 12.92 : ((share + 0.055) / 1.055) ** 2.4;
  });
  return 0.2126 * r + 0.7152 * g + 0.0722 * b;
}

function contrast(one: Colour, other: Colour): number {
  const [low = 0, high = 0] = [luminance(one), luminance(other)].sort((a, b) => a - b);
  return (high + 0.05) / (low + 0.05);
}

function colourIn(css: string): Colour {
  const [red = 0, green = 0, blue = 0] = (css.match(/\d+/g) ?? []).map(Number);
  return [red, green, blue];
}

function contrastOfLook(colour: Colour): number {
  const { background, ink } = lookOf(colour);
  return contrast(colourIn(background), inkOfStylesheet(ink));
}

/** The pixels of a picture: each colour with its alpha, so often. */
function pixels(...parts: readonly (readonly [Colour, number, number?])[]): Uint8ClampedArray {
  return Uint8ClampedArray.from(
    parts.flatMap(([colour, count, alpha = 255]) => Array.from({ length: count }, () => [...colour, alpha]).flat()),
  );
}

describe("SCREEN-046 the thickness of a spine", () => {
  test.each([
    [1, 0],
    [50, 0],
    [325, 0.5],
    [600, 1],
    [601, 1],
    [100_000, 1],
  ])("SCREEN-046 of %i pages is %d", (pages, thickness) => {
    expect(thicknessOf(pages)).toBe(thickness);
  });

  test("SCREEN-046 grows from 51 pages on and never falls", () => {
    expect(thicknessOf(51)).toBeGreaterThan(0);
    const thicknesses = Array.from({ length: 700 }, (_, pages) => thicknessOf(pages + 1));
    expect(thicknesses).toEqual([...thicknesses].sort((one, other) => one - other));
  });

  test("SCREEN-046 is that of 200 pages for a book without a page count", () => {
    expect(thicknessOf(undefined)).toBe(thicknessOf(200));
  });
});

describe("SCREEN-046 the colour of a title", () => {
  test("SCREEN-046 is the same each time, and titles differ", () => {
    const titles = ["The Fox and the Crow", "The Owl and the Pussycat", "The Tortoise and the Hare", "Aesop"];

    const colours = titles.map((title) => colourOfTitle(title).join(" "));

    expect(titles.map((title) => colourOfTitle(title).join(" "))).toEqual(colours);
    expect(new Set(colours).size).toBe(titles.length);
  });

  test("SCREEN-046 exists for an empty title", () => {
    expect(colourOfTitle("")).toHaveLength(3);
  });
});

describe("SCREEN-046 the main colour of a picture", () => {
  const red: Colour = [200, 20, 20];
  const white: Colour = [255, 255, 255];
  const grey: Colour = [128, 128, 128];

  test("SCREEN-046 of one colour is that colour", () => {
    expect(mainColour(pixels([[30, 90, 160], 6]))).toEqual([30, 90, 160]);
  });

  test("SCREEN-046 of mostly white and much red is red", () => {
    expect(mainColour(pixels([white, 60], [red, 40]))).toEqual(red);
  });

  test("SCREEN-046 of greys is grey", () => {
    expect(mainColour(pixels([grey, 10]))).toEqual(grey);
  });

  test("SCREEN-046 does not count transparent pixels", () => {
    expect(mainColour(pixels([red, 90, 0], [grey, 10]))).toEqual(grey);
  });

  test("SCREEN-046 is missing where no pixel is opaque", () => {
    expect(mainColour(pixels([red, 4, 0]))).toBeNull();
    expect(mainColour(new Uint8ClampedArray())).toBeNull();
  });
});

describe("SCREEN-046 the title on a spine reads at 7:1", () => {
  const steps = [0, 32, 64, 96, 128, 160, 192, 224, 255];

  test("SCREEN-046 on every colour of a cover", () => {
    const poor = steps.flatMap((red) =>
      steps.flatMap((green) =>
        steps
          .map((blue): Colour => [red, green, blue])
          .filter((colour) => contrastOfLook(colour) < 7),
      ),
    );

    expect(poor).toEqual([]);
  });

  test("SCREEN-046 on the colour of any title", () => {
    const poor = Array.from({ length: 720 }, (_, at) => `Book ${String(at)}`).filter(
      (title) => contrastOfLook(colourOfTitle(title)) < 7,
    );

    expect(poor).toEqual([]);
  });

  test("SCREEN-046 keeps a colour that reads already", () => {
    expect(lookOf([20, 30, 60])).toEqual({ background: "rgb(20 30 60)", ink: "light" });
    expect(lookOf([240, 230, 180])).toEqual({ background: "rgb(240 230 180)", ink: "dark" });
  });
});

test("SCREEN-046 the title runs along a spine in every browser", () => {
  const stylesheet = readFileSync(join(import.meta.dirname, "../app.css"), "utf8");

  // WebKit lays a text that is cut after some lines out from left to right, whatever its writing
  // mode, so a title is turned and not written from top to bottom.
  expect(stylesheet).not.toMatch(/writing-mode/);
  expect(stylesheet).toMatch(/\.spine-title \{[^}]*rotate\(90deg\)/);
});
