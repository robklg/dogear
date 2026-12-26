import { expect, test } from "vitest";

import { pageTheme } from "./theme";

/** The elements of the page that carry the theme, as index.html has them. */
function page(): { readonly root: HTMLElement; readonly bars: readonly HTMLMetaElement[] } {
  const bar = (media: string, content: string): HTMLMetaElement => {
    const meta = document.createElement("meta");
    meta.setAttribute("media", `(prefers-color-scheme: ${media})`);
    meta.setAttribute("content", content);
    return meta;
  };
  return { root: document.createElement("html"), bars: [bar("light", "#fdfcf8"), bar("dark", "#17181b")] };
}

test("SCREEN-054 a theme of the app marks the page and colours the bar of the browser, also on a device of the other theme", () => {
  const { root, bars } = page();
  const show = pageTheme(root, bars);

  show("dark");
  expect(root.getAttribute("data-theme")).toBe("dark");
  expect(bars.map((bar) => bar.getAttribute("content"))).toEqual(["#17181b", "#17181b"]);

  show("light");
  expect(root.getAttribute("data-theme")).toBe("light");
  expect(bars.map((bar) => bar.getAttribute("content"))).toEqual(["#fdfcf8", "#fdfcf8"]);
});

test("SCREEN-054 without a theme the device decides again", () => {
  const { root, bars } = page();
  const show = pageTheme(root, bars);
  show("dark");

  show(null);

  expect(root.hasAttribute("data-theme")).toBe(false);
  expect(bars.map((bar) => bar.getAttribute("content"))).toEqual(["#fdfcf8", "#17181b"]);
});

test("a page without a colour for the theme keeps the bar of the browser", () => {
  const root = document.createElement("html");
  const meta = document.createElement("meta");
  meta.setAttribute("content", "#abcdef");
  const show = pageTheme(root, [meta]);

  show("dark");

  expect(meta.getAttribute("content")).toBe("#abcdef");
});
