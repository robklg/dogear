// The theme of the page. `data-theme` on the root element overrides what the
// device prefers (app.css). The bar of the browser takes its colour from the
// `theme-color` elements of index.html, one for each theme of the device, so a
// chosen theme gives both of them its colour.
import type { Theme } from "./logic";

interface Root {
  setAttribute: (name: string, value: string) => void;
  removeAttribute: (name: string) => void;
}

interface Meta {
  getAttribute: (name: string) => string | null;
  setAttribute: (name: string, value: string) => void;
}

/** Show the page in a theme, or in that of the device with null. */
export function pageTheme(root: Root, bars: Iterable<Meta>): (theme: Theme | null) => void {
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
    for (const { meta, content } of own) {
      meta.setAttribute("content", chosen?.content ?? content);
    }
  };
}
