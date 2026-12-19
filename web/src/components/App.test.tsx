import { render, screen } from "@testing-library/preact";
import { http, HttpResponse } from "msw";
import { expect, test } from "vitest";

import { isServerHealthy } from "../api";
import { createServerStatus } from "../logic/server-status";
import { locale } from "../messages";
import { mockApi } from "../test/setup";
import { App } from "./App";

async function renderApp(): Promise<void> {
  const status = createServerStatus();
  render(<App status={status} />);
  await status.check(isServerHealthy);
}

test("the app says it is ready when the core server is healthy", async () => {
  await renderApp();

  expect(await screen.findByRole("status")).toHaveProperty("textContent", "Ready to read.");
});

test("the app says so when it cannot reach the core server", async () => {
  mockApi.use(http.get("*/health", () => HttpResponse.error()));

  await renderApp();

  expect(await screen.findByRole("status")).toHaveProperty(
    "textContent",
    "The app cannot reach its server.",
  );
});

test("the app speaks Dutch in the Dutch locale", async () => {
  locale.value = "nl";

  await renderApp();

  expect(await screen.findByRole("status")).toHaveProperty("textContent", "Klaar om te lezen.");
});
