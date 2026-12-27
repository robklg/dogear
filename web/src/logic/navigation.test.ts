import { expect, test } from "vitest";

import { fakeHistory } from "../test/fakes";
import { createNavigation } from "./navigation";

test("a page opened on the root shows the books at depth 0", () => {
  const history = fakeHistory("/");
  const navigation = createNavigation(history);

  expect(navigation.route.value).toBe("books");
  expect(history.entries()).toEqual([{ path: "/", depth: 0 }]);
});

test("a screen that a person opens is a new entry, one deeper, and Back moves to the one before", async () => {
  const history = fakeHistory("/");
  const navigation = createNavigation(history);
  history.onMove(navigation.follow);

  navigation.open("findBook");
  navigation.open("checkBook");
  expect(navigation.route.value).toBe("checkBook");
  expect(history.entries()).toEqual([
    { path: "/", depth: 0 },
    { path: "/books/find", depth: 1 },
    { path: "/books/new", depth: 2 },
  ]);

  navigation.back();
  await history.moved();
  expect(navigation.route.value).toBe("findBook");
});

test.each([
  ["/books/new", ["/", "/books/find", "/books/new"]],
  ["/books/find", ["/", "/books/find"]],
  ["/account", ["/", "/account"]],
])("a page opened on %s writes the screens before it into the history", (path, paths) => {
  const history = fakeHistory(path);
  const navigation = createNavigation(history);

  expect(history.entries().map((entry) => entry.path)).toEqual(paths);
  expect(history.entries().map((entry) => entry.depth)).toEqual(paths.map((_path, depth) => depth));
  expect(history.current()).toBe(paths.length - 1);
  expect(navigation.route.value).toBe(path === "/books/new" ? "checkBook" : path === "/account" ? "account" : "findBook");
});

test("SCREEN-090 the celebration has a path, with the book and the books before it", () => {
  const history = fakeHistory("/books/current/finished");

  const navigation = createNavigation(history);

  expect(navigation.route.value).toBe("celebration");
  expect(history.entries().map((entry) => entry.path)).toEqual(["/", "/books/current", "/books/current/finished"]);
});

test("SCREEN-084 the themes screen stands after the account screen", () => {
  const history = fakeHistory("/themes");

  const navigation = createNavigation(history);

  expect(navigation.route.value).toBe("themes");
  expect(history.entries().map((entry) => entry.path)).toEqual(["/", "/account", "/themes"]);
});

test("a page that a reload shows again keeps its entries", () => {
  const history = fakeHistory("/books/new");
  createNavigation(history);
  const before = history.entries();

  const reloaded = createNavigation(history);

  expect(history.entries()).toEqual(before);
  expect(reloaded.route.value).toBe("checkBook");
});

test("a path that no screen has shows the books and is replaced by the root", () => {
  const history = fakeHistory("/nowhere");
  const navigation = createNavigation(history);

  expect(navigation.route.value).toBe("books");
  expect(history.entries()).toEqual([{ path: "/", depth: 0 }]);
});

test("Back of a screen that opens at depth 0 goes to its parent without leaving the app", () => {
  const history = fakeHistory("/");
  const navigation = createNavigation(history);
  history.replaceCurrent({ path: "/account", depth: 0 });
  navigation.follow();

  navigation.back();

  expect(navigation.route.value).toBe("books");
  expect(history.entries()).toEqual([{ path: "/", depth: 0 }]);
});

test("home goes back by the depth, and does nothing at depth 0", async () => {
  const history = fakeHistory("/");
  const navigation = createNavigation(history);
  history.onMove(navigation.follow);
  navigation.home();
  expect(history.current()).toBe(0);

  navigation.open("findBook");
  navigation.open("checkBook");
  navigation.home();
  await history.moved();

  expect(navigation.route.value).toBe("books");
  expect(history.current()).toBe(0);
});

test("the paths of the screens are those of the table", () => {
  const navigation = createNavigation(fakeHistory("/"));

  expect(["books", "findBook", "checkBook", "account"].map((route) => navigation.pathOf(route as "books"))).toEqual([
    "/",
    "/books/find",
    "/books/new",
    "/account",
  ]);
});
