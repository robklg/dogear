import { afterEach, expect, test } from "vitest";

import { browserHistory } from "./history";

afterEach(() => {
  window.history.replaceState(null, "", "/");
});

test("an entry that the app did not write has no depth", () => {
  window.history.replaceState(null, "", "/account");

  expect(browserHistory(window).entry()).toEqual({ path: "/account", depth: null });
});

test("an entry that the app wrote holds its path and its depth", () => {
  const history = browserHistory(window);

  history.push("/books/find", 1);
  expect(history.entry()).toEqual({ path: "/books/find", depth: 1 });

  history.replace("/books/new", 2);
  expect(history.entry()).toEqual({ path: "/books/new", depth: 2 });
});

test("a state that holds no depth gives none", () => {
  window.history.replaceState({ depth: "deep" }, "", "/");

  expect(browserHistory(window).entry().depth).toBeNull();
});
