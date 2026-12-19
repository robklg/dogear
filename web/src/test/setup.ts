// Every test runs against the mock API that is generated from the HTTP
// contract. A request that the contract does not describe fails the test.
import { faker } from "@faker-js/faker";
import { cleanup } from "@testing-library/preact";
import { setupServer } from "msw/node";
import { afterAll, afterEach, beforeAll, beforeEach } from "vitest";

import { getDogearMock } from "../api/generated/client.msw";
import { locale } from "../messages";

export const mockApi = setupServer(...getDogearMock());

// The browser resolves a relative address against the page; Node does not.
const nodeFetch = globalThis.fetch;
globalThis.fetch = (input, init) =>
  nodeFetch(typeof input === "string" ? new URL(input, location.href) : input, init);

beforeAll(() => {
  mockApi.listen({ onUnhandledFrame: "error" });
});

beforeEach(() => {
  faker.seed(1);
  locale.value = "en";
});

afterEach(() => {
  cleanup();
  mockApi.resetHandlers();
});

afterAll(() => {
  mockApi.close();
});
