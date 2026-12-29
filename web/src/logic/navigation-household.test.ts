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

test("SCREEN-098 the household opens as a new entry over the screen that shows", () => {
  const history = fakeHistory("/account");
  const navigation = createNavigation(history);

  navigation.open("household");

  expect(navigation.route.value).toBe("household");
  expect(history.entries().at(-1)).toEqual({ path: "/household", depth: 2 });
});
