// How the spine of a book looks: how thick it is and in what colour. The sizes
// themselves are tokens of app.css, which also holds the two inks.

/** Red, green and blue, from 0 to 255. */
export type Colour = readonly [number, number, number];

/** What a spine shows in its colour, and the ink of its title. */
export interface Look {
  readonly background: string;
  readonly ink: "dark" | "light";
}

// The page counts at which a spine is at its thinnest and at its thickest.
const THINNEST_PAGES = 50;
const THICKEST_PAGES = 600;
/** What a book without a page count counts as. */
const USUAL_PAGES = 200;

// The colour of a title: its hue is that of the title, the rest is fixed.
const TITLE_SATURATION = 0.45;
const TITLE_LIGHTNESS = 0.35;

// The inks of --spine-dark-ink and --spine-light-ink. spine.test.ts holds them equal.
const DARK_INK: Colour = [28, 27, 26];
const LIGHT_INK: Colour = [253, 252, 248];
/** The contrast that the title keeps with its spine. */
const CONTRAST = 7;
/** The share of the way to white or black that the colour takes at each step. */
const STEP = 0.04;

// A picture is counted in groups of colours that differ by less than this in each channel.
const GROUP = 32;
/** A pixel that is less opaque than this does not count. */
const OPAQUE = 128;
/** The spread of its channels from which a group is a colour and not grey, white or black. */
const COLOURFUL = 48;
/** How much more a colour counts than grey, white or black. */
const COLOUR_WEIGHT = 3;

/** From 0 for the thinnest spine to 1 for the thickest. */
export function thicknessOf(pageCount: number | undefined): number {
  const share = ((pageCount ?? USUAL_PAGES) - THINNEST_PAGES) / (THICKEST_PAGES - THINNEST_PAGES);
  return Math.min(1, Math.max(0, share));
}

/** The hue of a text, from 0 to 359, the same on every device. */
function hueOf(text: string): number {
  let hash = 0x811c9dc5;
  for (const character of text) {
    hash = Math.imul(hash ^ (character.codePointAt(0) ?? 0), 0x01000193) >>> 0;
  }
  return hash % 360;
}

export function colourOfTitle(title: string): Colour {
  const hue = hueOf(title);
  const spread = TITLE_SATURATION * Math.min(TITLE_LIGHTNESS, 1 - TITLE_LIGHTNESS);
  const channel = (offset: number): number => {
    const place = (offset + hue / 30) % 12;
    return Math.round(255 * (TITLE_LIGHTNESS - spread * Math.max(-1, Math.min(place - 3, 9 - place, 1))));
  };
  return [channel(0), channel(8), channel(4)];
}

interface Group {
  weight: number;
  count: number;
  sums: [number, number, number];
}

/** The colour that a picture is mostly of, a colour before grey, or null where no pixel is opaque. */
export function mainColour(pixels: Uint8ClampedArray): Colour | null {
  const groups = new Map<string, Group>();
  for (let at = 0; at < pixels.length; at += 4) {
    const [red = 0, green = 0, blue = 0, alpha = 0] = pixels.subarray(at, at + 4);
    if (alpha < OPAQUE) {
      continue;
    }
    const key = [red, green, blue].map((value) => Math.floor(value / GROUP)).join(" ");
    const group = groups.get(key) ?? { weight: 0, count: 0, sums: [0, 0, 0] };
    const isColourful = Math.max(red, green, blue) - Math.min(red, green, blue) >= COLOURFUL;
    group.weight += isColourful ? COLOUR_WEIGHT : 1;
    group.count += 1;
    group.sums = [group.sums[0] + red, group.sums[1] + green, group.sums[2] + blue];
    groups.set(key, group);
  }
  const [heaviest] = [...groups.values()].sort((one, other) => other.weight - one.weight);
  if (heaviest === undefined) {
    return null;
  }
  const mean = (sum: number): number => Math.round(sum / heaviest.count);
  return [mean(heaviest.sums[0]), mean(heaviest.sums[1]), mean(heaviest.sums[2])];
}

/** The relative luminance of WCAG. */
function luminance([red, green, blue]: Colour): number {
  const linear = (value: number): number => {
    const share = value / 255;
    return share <= 0.04045 ? share / 12.92 : ((share + 0.055) / 1.055) ** 2.4;
  };
  return 0.2126 * linear(red) + 0.7152 * linear(green) + 0.0722 * linear(blue);
}

function contrast(one: Colour, other: Colour): number {
  const lighter = Math.max(luminance(one), luminance(other));
  const darker = Math.min(luminance(one), luminance(other));
  return (lighter + 0.05) / (darker + 0.05);
}

/**
 * The colour as the background of a spine, with the ink that contrasts more
 * with it. It is made lighter under the dark ink, or darker under the light
 * one, until the title reads.
 */
export function lookOf(colour: Colour): Look {
  const ink = contrast(colour, DARK_INK) >= contrast(colour, LIGHT_INK) ? "dark" : "light";
  const [text, end] = ink === "dark" ? [DARK_INK, 255] : [LIGHT_INK, 0];
  let shown = colour;
  for (let share = STEP; contrast(shown, text) < CONTRAST && share <= 1; share += STEP) {
    const towards = (value: number): number => Math.round(value + (end - value) * share);
    shown = [towards(colour[0]), towards(colour[1]), towards(colour[2])];
  }
  return { background: `rgb(${shown.join(" ")})`, ink };
}
