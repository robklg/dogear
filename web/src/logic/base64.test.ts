import { expect, test } from "vitest";

import { base64Of } from "./base64";

test("bytes are written in base64 with padding", () => {
  expect(base64Of(new Uint8Array([]))).toBe("");
  expect(base64Of(new Uint8Array([77]))).toBe("TQ==");
  expect(base64Of(new Uint8Array([77, 97]))).toBe("TWE=");
  expect(base64Of(new Uint8Array([77, 97, 110]))).toBe("TWFu");
});

test("bytes beyond one chunk are written whole", () => {
  const bytes = new Uint8Array(100_000).fill(255);
  expect(atob(base64Of(bytes)).length).toBe(100_000);
});
