import { expect, test, vi } from "vitest";

import { pageTheme, paperOf } from "./theme";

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

test("SCREEN-054 a further theme marks the page and gives both bars the colour of its paper", () => {
  const { root, bars } = page();
  const show = pageTheme(root, bars, (theme) => `paper of ${theme}`);

  show("meadow");

  expect(root.getAttribute("data-theme")).toBe("meadow");
  expect(bars.map((bar) => bar.getAttribute("content"))).toEqual(["paper of meadow", "paper of meadow"]);
});

test.each(["light", "dark", null] as const)(
  "SCREEN-054 after a further theme, %s is as before and reads no paper",
  (chosen) => {
    const { root, bars } = page();
    const paperOf = vi.fn(() => "#062a3a");
    const show = pageTheme(root, bars, paperOf);
    show("deep_sea");
    paperOf.mockClear();

    show(chosen);

    const content = bars.map((bar) => bar.getAttribute("content"));
    expect(content).toEqual(
      chosen === "light" ? ["#fdfcf8", "#fdfcf8"] : chosen === "dark" ? ["#17181b", "#17181b"] : ["#fdfcf8", "#17181b"],
    );
    expect(paperOf).not.toHaveBeenCalled();
  },
);

test("SCREEN-054 a bar without a media query takes no paper for light or dark", () => {
  const meta = document.createElement("meta");
  meta.setAttribute("content", "#abcdef");
  const paperOf = vi.fn(() => "#062a3a");
  const show = pageTheme(document.createElement("html"), [meta], paperOf);

  show("dark");

  expect(meta.getAttribute("content")).toBe("#abcdef");
  expect(paperOf).not.toHaveBeenCalled();
});

test("SCREEN-054 the element that the paper is read from is gone again", () => {
  const before = document.body.childElementCount;
  const style = document.createElement("style");
  style.textContent = '[data-theme="meadow"] { background-color: rgb(1, 2, 3); }';
  document.head.append(style);

  expect(paperOf(document)("meadow")).toBe("rgb(1, 2, 3)");

  expect(document.body.childElementCount).toBe(before);
  style.remove();
});

test("a page without a colour for the theme keeps the bar of the browser", () => {
  const root = document.createElement("html");
  const meta = document.createElement("meta");
  meta.setAttribute("content", "#abcdef");
  const show = pageTheme(root, [meta]);

  show("dark");

  expect(meta.getAttribute("content")).toBe("#abcdef");
});
