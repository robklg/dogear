// Text that does not stand upright on its photo.
import type { Orientation, Quarters, ScannedPage } from "./ports";

/** Whether the app turns a photo upright by itself, or tells the reader, who turns it (SCAN-055, SCAN-056). */
export const TURNING: "itself" | "reader" = "itself";

/** The orientation of the pages with words on a photo, or null where they are upright or differ. */
export function orientationOf(pages: readonly ScannedPage[]): Orientation | null {
  const [first, ...others] = pages.filter((page) => page.words > 0).map((page) => page.orientation ?? null);
  return first !== undefined && others.every((other) => other === first) ? first : null;
}

/** Whether a photo has pages with words and each of them is upright. A photo without words proves nothing. */
export function isReadUpright(pages: readonly ScannedPage[]): boolean {
  const withWords = pages.filter((page) => page.words > 0);
  return withWords.length > 0 && withWords.every((page) => page.orientation === undefined);
}

const UPRIGHT: Readonly<Record<Orientation, Quarters>> = { left: 1, bottom: 2, right: 3 };

/** The quarters clockwise that bring the top of the page to the top of the photo. */
export function quartersToUpright(orientation: Orientation): Quarters {
  return UPRIGHT[orientation];
}
