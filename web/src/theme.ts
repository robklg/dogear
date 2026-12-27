// The theme of the page. `data-theme` on the root element overrides what the
// device prefers (app.css). The bar of the browser takes its colour from the
// `theme-color` elements of index.html, one for each theme of the device, so a
// chosen theme gives both of them its colour.
import { freeThemes, type Theme } from "./logic/themes";

interface Root {
  setAttribute: (name: string, value: string) => void;
  removeAttribute: (name: string) => void;
}

interface Meta {
  getAttribute: (name: string) => string | null;
  setAttribute: (name: string, value: string) => void;
}

/**
 * Reads the paper of a theme from a hidden element with that theme, so no list repeats a colour. The page itself
 * does not tell it: the reading screen keeps the dark paper in every theme.
 */
export function paperOf(page: Document): (theme: Theme) => string {
  return (theme) => {
    const sample = page.createElement("div");
    sample.hidden = true;
    sample.setAttribute("data-theme", theme);
    page.body.append(sample);
    const colour = getComputedStyle(sample).backgroundColor;
    sample.remove();
    return colour;
  };
}

/** The paper of a further theme, or undefined for the device, light and dark, which index.html gives their colours. */
function paperOfFurther(theme: Theme | null, paper: ((theme: Theme) => string) | undefined): string | undefined {
  return theme === null || freeThemes.includes(theme) ? undefined : paper?.(theme);
}

/** Show the page in a theme, or in that of the device with null. */
export function pageTheme(
  root: Root,
  bars: Iterable<Meta>,
  paper?: (theme: Theme) => string,
): (theme: Theme | null) => void {
  // Read before the first change, so that the device can decide again.
  const own = [...bars].map((meta) => ({
    meta,
    media: meta.getAttribute("media") ?? "",
    content: meta.getAttribute("content") ?? "",
  }));
  return (theme) => {
    if (theme === null) {
      root.removeAttribute("data-theme");
    } else {
      root.setAttribute("data-theme", theme);
    }
    const chosen = theme === null ? undefined : own.find(({ media }) => media.includes(theme));
    const further = paperOfFurther(theme, paper);
    for (const { meta, content } of own) {
      meta.setAttribute("content", further ?? chosen?.content ?? content);
    }
  };
}
