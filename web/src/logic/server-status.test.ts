import { expect, test } from "vitest";

import { createServerStatus } from "./server-status";

test("the state is checking until the core server has answered", () => {
  const status = createServerStatus();

  expect(status.state.value).toBe("checking");
});

test("the state is ready when the core server is healthy", async () => {
  const status = createServerStatus();

  await status.check(() => Promise.resolve(true));

  expect(status.state.value).toBe("ready");
});

test("the state is unreachable when the core server is not healthy", async () => {
  const status = createServerStatus();

  await status.check(() => Promise.resolve(false));

  expect(status.state.value).toBe("unreachable");
});
