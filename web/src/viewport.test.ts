import { expect, test } from "vitest";

import { followKeyboard } from "./viewport";

type Listener = () => void;

/** The visual viewport of a browser, as far as the app uses it. */
function fakeViewport(height: number, offsetTop = 0): {
  viewport: Parameters<typeof followKeyboard>[0];
  resizeTo: (height: number, offsetTop?: number) => void;
  listeners: () => number;
} {
  const listeners = new Map<string, Set<Listener>>();
  const state = { height, offsetTop };
  const viewport = {
    get height(): number {
      return state.height;
    },
    get offsetTop(): number {
      return state.offsetTop;
    },
    addEventListener: (type: string, listener: Listener): void => {
      listeners.set(type, (listeners.get(type) ?? new Set()).add(listener));
    },
    removeEventListener: (type: string, listener: Listener): void => {
      listeners.get(type)?.delete(listener);
    },
  };
  return {
    viewport,
    resizeTo: (next, top = 0) => {
      state.height = next;
      state.offsetTop = top;
      listeners.get("resize")?.forEach((listener) => {
        listener();
      });
    },
    listeners: () => Array.from(listeners.values()).reduce((count, set) => count + set.size, 0),
  };
}

/** A window of this height, and the root element whose properties the app sets. */
function page(innerHeight: number): {
  window: { innerHeight: number };
  root: { style: { setProperty: (name: string, value: string) => void } };
  keyboard: () => string | undefined;
} {
  const properties = new Map<string, string>();
  return {
    window: { innerHeight },
    root: {
      style: {
        setProperty: (name, value) => {
          properties.set(name, value);
        },
      },
    },
    keyboard: () => properties.get("--keyboard"),
  };
}

test("the height that the keyboard takes from the visual viewport is the space for the action bar", () => {
  const { viewport } = fakeViewport(500);
  const { window, root, keyboard } = page(800);

  followKeyboard(viewport, window, root);

  expect(keyboard()).toBe("300px");
});

test("a viewport that is scrolled down takes its offset off the keyboard", () => {
  const { viewport } = fakeViewport(500, 100);
  const { window, root, keyboard } = page(800);

  followKeyboard(viewport, window, root);

  expect(keyboard()).toBe("200px");
});

test("a viewport as high as the window leaves no space, and never a negative one", () => {
  const equal = page(800);
  followKeyboard(fakeViewport(800).viewport, equal.window, equal.root);
  const taller = page(800);
  followKeyboard(fakeViewport(900).viewport, taller.window, taller.root);

  expect([equal.keyboard(), taller.keyboard()]).toEqual(["0px", "0px"]);
});

test("a resize of the viewport updates the space, and after the stop it does not", () => {
  const { viewport, resizeTo, listeners } = fakeViewport(800);
  const { window, root, keyboard } = page(800);
  const stop = followKeyboard(viewport, window, root);
  expect(keyboard()).toBe("0px");

  resizeTo(450);
  expect(keyboard()).toBe("350px");

  stop();
  resizeTo(800);
  expect(keyboard()).toBe("350px");
  expect(listeners()).toBe(0);
});
