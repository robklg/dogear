// Every test runs against the mock API, which is generated from the HTTP
// contract. A request that the contract does not describe fails the test.
import { faker } from "@faker-js/faker";
import { cleanup } from "@testing-library/preact";
import { setupServer } from "msw/node";
import { afterAll, afterEach, beforeAll, beforeEach, expect } from "vitest";

import { takeFaults } from "../logic/faults";
import { locale } from "../messages";
import { mockApiHandlers } from "../mock/handlers";

export const mockApi = setupServer(...mockApiHandlers());

// The browser resolves a relative address against the page; Node does not.
const nodeFetch = globalThis.fetch;
globalThis.fetch = async (input, init) =>
  nodeFetch(typeof input === "string" ? new URL(input, location.href) : input, init);

beforeAll(() => {
  mockApi.listen({ onUnhandledFrame: "error" });
});

beforeEach(() => {
  faker.seed(1);
  locale.value = "en";
  takeFaults();
});

afterEach(() => {
  cleanup();
  mockApi.resetHandlers();
  // A test that causes a fault takes it with `takeFaults` and asserts it. A
  // fault that is left here is one that the test did not expect.
  expect(takeFaults(), "faults that the test left").toEqual([]);
});

afterAll(() => {
  mockApi.close();
});
