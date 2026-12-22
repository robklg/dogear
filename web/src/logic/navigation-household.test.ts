import { expect, test } from "vitest";

import { fakeHistory } from "../test/fakes";
import { createNavigation } from "./navigation";

test("SCREEN-015 a page opened on the household writes the account screen before it, and Back goes there", async () => {
  const history = fakeHistory("/household");
  const navigation = createNavigation(history);
  history.onMove(navigation.follow);

  expect(history.entries().map((entry) => entry.path)).toEqual(["/", "/account", "/household"]);
  expect(navigation.route.value).toBe("household");

  navigation.back();
  await history.moved();
  expect(navigation.route.value).toBe("account");
});

test("SCREEN-015 the account screen opens the household as a new entry", () => {
  const history = fakeHistory("/account");
  const navigation = createNavigation(history);

  navigation.open("household");

  expect(navigation.route.value).toBe("household");
  expect(history.entries().at(-1)).toEqual({ path: "/household", depth: 2 });
});
