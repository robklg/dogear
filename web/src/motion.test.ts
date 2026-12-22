import { readFileSync } from "node:fs";
import { join } from "node:path";
import { afterEach, expect, test, vi } from "vitest";

import { changeScreen } from "./motion";

const NO_PREFERENCE = "(prefers-reduced-motion: no-preference)";

/** The device says whether the person asks for reduced motion. */
function device(options: { readonly reducedMotion: boolean; readonly transitions: boolean }): {
  readonly startViewTransition: ReturnType<typeof vi.fn>;
} {
  const startViewTransition = vi.fn((update: () => Promise<void>) => {
    void update();
    return {};
  });
  vi.stubGlobal(
    "matchMedia",
    (query: string) => ({ matches: query === NO_PREFERENCE && !options.reducedMotion }),
  );
  Object.defineProperty(document, "startViewTransition", {
    configurable: true,
    value: options.transitions ? startViewTransition : undefined,
  });
  return { startViewTransition };
}

// A test that gives the document a view transition takes it away again.
afterEach(() => {
  Reflect.deleteProperty(document, "startViewTransition");
});

test("SCREEN-011 a device that asks for reduced motion changes the screen at once, with no transition", () => {
  const { startViewTransition } = device({ reducedMotion: true, transitions: true });
  const update = vi.fn();

  changeScreen(update);

  expect(update).toHaveBeenCalledTimes(1);
  expect(startViewTransition).not.toHaveBeenCalled();
});

test("SCREEN-011 a browser without view transitions changes the screen at once", () => {
  device({ reducedMotion: false, transitions: false });
  const update = vi.fn();

  changeScreen(update);

  expect(update).toHaveBeenCalledTimes(1);
});

test("SCREEN-011 a browser that cannot tell the preference changes the screen at once", () => {
  const startViewTransition = vi.fn();
  Object.defineProperty(document, "startViewTransition", { configurable: true, value: startViewTransition });
  vi.stubGlobal("matchMedia", undefined);
  const update = vi.fn();

  changeScreen(update);

  expect(update).toHaveBeenCalledTimes(1);
  expect(startViewTransition).not.toHaveBeenCalled();
});

test("SCREEN-011 with view transitions and no preference, the screen changes inside the transition", () => {
  const { startViewTransition } = device({ reducedMotion: false, transitions: true });
  const update = vi.fn();

  changeScreen(update);

  expect(startViewTransition).toHaveBeenCalledTimes(1);
  expect(update).toHaveBeenCalledTimes(1);
});

/** The rules of a stylesheet outside every media query that waits for no preference. */
function outsideNoPreference(stylesheet: string): string {
  let rest = stylesheet;
  for (;;) {
    const start = rest.indexOf(`@media ${NO_PREFERENCE}`);
    if (start === -1) {
      return rest;
    }
    let depth = 0;
    let end = start;
    for (let at = rest.indexOf("{", start); at < rest.length; at += 1) {
      depth += rest[at] === "{" ? 1 : rest[at] === "}" ? -1 : 0;
      if (depth === 0) {
        end = at + 1;
        break;
      }
    }
    rest = rest.slice(0, start) + rest.slice(end);
  }
}

const MOTION = /\banimation\b|\banimation-[a-z-]+\b|\btransition\b|\btransition-[a-z-]+\b|@keyframes|view-transition-name|::view-transition/;

test("SCREEN-011 the stylesheet moves nothing outside the media query for no preference", () => {
  const stylesheet = readFileSync(join(import.meta.dirname, "app.css"), "utf8");

  expect(MOTION.test(stylesheet)).toBe(true);
  expect(MOTION.exec(outsideNoPreference(stylesheet))).toBeNull();
});

test("SCREEN-011 a declaration of motion outside the media query is found", () => {
  const sample = `main { animation: enter 200ms; }\n@media ${NO_PREFERENCE} { main { animation: enter 200ms; } }`;

  expect(MOTION.exec(outsideNoPreference(sample))).not.toBeNull();
  expect(MOTION.exec(outsideNoPreference(`@media ${NO_PREFERENCE} { main { animation: enter 200ms; } }`))).toBeNull();
});
