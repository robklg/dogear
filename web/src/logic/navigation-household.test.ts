import { expect, test } from "vitest";

import { fakeHistory } from "../test/fakes";
import { createNavigation } from "./navigation";

test.each([
  ["/household", "household", ["/", "/household"]],
  ["/household/reader", "householdReader", ["/", "/household", "/household/reader"]],
  [
    "/household/reader/settings",
    "readerSettings",
    ["/", "/household", "/household/reader", "/household/reader/settings"],
  ],
  ["/household/reader/graphs", "readerGraphs", ["/", "/household", "/household/reader", "/household/reader/graphs"]],
  ["/household/reader/books", "readerBooks", ["/", "/household", "/household/reader", "/household/reader/books"]],
  [
    "/household/reader/book",
    "readerBook",
    ["/", "/household", "/household/reader", "/household/reader/books", "/household/reader/book"],
  ],
  ["/household/reader/session", "readerSession", ["/", "/household", "/household/reader", "/household/reader/session"]],
  [
    "/household/reader/book/session",
    "readerBookSession",
    [
      "/",
      "/household",
      "/household/reader",
      "/household/reader/books",
      "/household/reader/book",
      "/household/reader/book/session",
    ],
  ],
] as const)("SCREEN-015 a page opened on %s writes the screens before it", async (path, route, line) => {
  const history = fakeHistory(path);
  const navigation = createNavigation(history);
  history.onMove(navigation.follow);

  expect(history.entries().map((entry) => entry.path)).toEqual(line);
  expect(navigation.route.value).toBe(route);

  navigation.back();
  await history.moved();
  expect(history.entry().path).toBe(line.at(-2));
});

test.each([
  ["/", []],
  ["/account", ["account"]],
] as const)("SCREEN-104 from a book of a reader the history goes to the household in one move, from %s", async (path, first) => {
  const history = fakeHistory(path);
  const navigation = createNavigation(history);
  history.onMove(navigation.follow);
  for (const route of [...first, "household", "householdReader", "readerBooks", "readerBook"] as const) {
    navigation.open(route);
  }
  let moves = 0;
  history.onMove(() => {
    moves += 1;
  });

  navigation.backTo("household");
  await history.moved();

  expect(moves).toBe(1);
  expect(navigation.route.value).toBe("household");
  expect(history.entry().path).toBe("/household");
});

test("SCREEN-104 on an entry without a depth, going back to the household replaces it", () => {
  const history = fakeHistory("/");
  const navigation = createNavigation(history);
  history.replace("/household/reader/book", 0);
  navigation.follow();

  navigation.backTo("household");

  expect(history.entry()).toEqual({ path: "/household", depth: 0 });
  expect(navigation.route.value).toBe("household");
});

test("SCREEN-098 the household opens as a new entry over the screen that shows", () => {
  const history = fakeHistory("/account");
  const navigation = createNavigation(history);

  navigation.open("household");

  expect(navigation.route.value).toBe("household");
  expect(history.entries().at(-1)).toEqual({ path: "/household", depth: 2 });
});
