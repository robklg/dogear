import { defineConfig } from "orval";

// The client and the mock API are written from the HTTP contract. `make generate`
// writes them; `make check` writes them elsewhere and compares.
const output = process.env["DOGEAR_GENERATED_OUTPUT"] ?? "src/api/generated";

export default defineConfig({
  dogear: {
    input: "../api/openapi.yaml",
    output: {
      target: `${output}/client.ts`,
      client: "fetch",
      mode: "split",
      mock: true,
      baseUrl: "/api",
      clean: true,
      // An optional property is left out of mock data, never set to undefined,
      // as the compiler option exactOptionalPropertyTypes requires.
      override: { mock: { exactOptional: true } },
    },
  },
});
