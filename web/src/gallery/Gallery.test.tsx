import { render, screen, within } from "@testing-library/preact";
import { expect, test } from "vitest";

import { Gallery } from "./Gallery";

test("the gallery shows every component in the light and in the dark theme", () => {
  render(<Gallery />);

  for (const theme of ["light", "dark"]) {
    const samples = screen.getByRole("region", { name: `The ${theme} theme` });
    expect(samples.dataset["theme"]).toBe(theme);
    expect(within(samples).getAllByRole("heading", { level: 2 }).map((heading) => heading.textContent)).toEqual([
      "Screen frame",
      "Screen frame, dark",
      "Button",
      "Link",
      "Fields",
      "Settings",
      "Notices",
      "Figure",
      "Score",
      "Cover",
      "Bookshelf",
      "The last reading session of a book",
      "Photos of pages",
      "Statistics",
      "Graphs",
      "Actions at the end",
      "An action that asks first",
      "Mark",
    ]);
  }
});

test("the gallery opens at its top, although its samples of a screen take the focus", () => {
  render(<Gallery />);

  expect(document.activeElement).toBe(screen.getByRole("heading", { level: 1, name: "Gallery" }));
});
