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

test("SCAN-057 the gallery shows the button and the camera for pages while reading in each state", () => {
  render(<Gallery />);

  for (const theme of ["light", "dark"]) {
    const samples = screen.getByRole("region", { name: `The ${theme} theme` });
    const names = Array.from(samples.querySelectorAll<HTMLElement>("[data-sample^='reading-camera-']"), (sample) =>
      sample.getAttribute("data-sample"),
    );
    expect(names).toEqual(
      ["button", "counted", "open", "request", "retaking", "failed", "dutch"].map((name) => `reading-camera-${name}`),
    );
  }
});

test("SCAN-065 SCAN-066 the gallery shows photos that are being read and that can still change", () => {
  render(<Gallery />);

  for (const theme of ["light", "dark"]) {
    const samples = screen.getByRole("region", { name: `The ${theme} theme` });
    const sample = (name: string): Element | null => samples.querySelector(`[data-sample='${name}']`);
    for (const name of ["scan-being-read", "scan-being-read-dutch"]) {
      expect(sample(name)?.querySelector(".being-read .spinner")).not.toBeNull();
      expect(sample(name)?.querySelector(".page-tag > .dots")).not.toBeNull();
    }
    expect(sample("scan-being-read-dutch")?.textContent).toContain("Bezig…");
    expect(sample("scan-provisional-details")?.textContent).toContain("This can still change.");
  }
});

test("SCREEN-015 SCREEN-099 the gallery shows the screens of a parent", () => {
  render(<Gallery />);

  for (const theme of ["light", "dark"]) {
    const samples = screen.getByRole("region", { name: `The ${theme} theme` });
    const names = Array.from(samples.querySelectorAll<HTMLElement>("[data-sample^='parent-']"), (sample) =>
      sample.getAttribute("data-sample"),
    );
    expect(names).toEqual(
      [
        "app-bar",
        "household",
        "reader",
        "reader-not-today",
        "reader-streak-over",
        "reader-none",
        "reader-offline",
        "reader-earlier",
        "reader-books",
        "reader-books-none",
        "reader-book",
        "reader-session",
        "reader-session-open",
        "reader-session-no-summary",
        "reader-session-awaited",
        "reader-session-offline",
        "reader-graphs",
        "reader-settings",
        "reader-settings-above",
        "reader-settings-below",
        "reader-settings-no-birth-date",
        "reader-settings-edit",
        "account",
        "books",
      ].map((name) => `parent-${name}`),
    );
  }
});

test("SCREEN-106 SCREEN-107 the gallery shows the skip of a summary and the ways back to it", () => {
  render(<Gallery />);

  for (const theme of ["light", "dark"]) {
    const samples = screen.getByRole("region", { name: `The ${theme} theme` });
    const names = Array.from(
      samples.querySelectorAll<HTMLElement>("[data-sample^='summary-'], [data-sample='book-write-summary']"),
      (sample) => sample.getAttribute("data-sample"),
    );
    expect(names).toEqual([
      ...["explorer", "navigator", "starter", "skipped", "after-back"].map((name) => `summary-${name}`),
      "book-write-summary",
    ]);
  }
});

test("SCREEN-102 the gallery shows the note that a reader reads about what a parent sees", () => {
  render(<Gallery />);

  for (const theme of ["light", "dark"]) {
    const samples = screen.getByRole("region", { name: `The ${theme} theme` });
    const sample = samples.querySelector("[data-sample='reader-account']");
    expect(sample?.textContent).toContain("A parent in your household can see");
  }
});

test("SCREEN-094 the gallery shows the note of the kept photos for seven days and for one", () => {
  render(<Gallery />);

  for (const theme of ["light", "dark"]) {
    const samples = screen.getByRole("region", { name: `The ${theme} theme` });
    const sample = samples.querySelector("[data-sample='kept-photos']");
    expect(sample?.textContent).toContain("for 7 days");
    expect(sample?.textContent).toContain("for 1 day,");
  }
});

test("SCREEN-084 the books screens of the gallery show the balance as the way to the themes", () => {
  render(<Gallery themes={["light"]} />);

  // Three samples of the books screen with a balance of 240 or 45, and the one with a challenge.
  const ways = screen.getAllByRole("link", { name: /^You have \d+ dog-ears\.$/ });

  expect(ways).toHaveLength(4);
});

test("the gallery shows one section in a theme that is asked for, and leads to each theme", () => {
  render(<Gallery themes={["deep_sea"]} />);

  expect(screen.getAllByRole("region", { name: /^The .* theme$/ }).map((section) => section.dataset["theme"])).toEqual([
    "deep_sea",
  ]);
  expect(screen.getByRole("link", { name: "northern_lights" }).getAttribute("href")).toBe(
    "/gallery?theme=northern_lights",
  );
});

test("the gallery opens at its top, although its samples of a screen take the focus", () => {
  render(<Gallery />);

  expect(document.activeElement).toBe(screen.getByRole("heading", { level: 1, name: "Gallery" }));
});
