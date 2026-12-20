import { defineConfig } from "orval";

// The client, the mock API and the validators are written from the HTTP
// contract. `make generate` writes them; `make check` writes them elsewhere
// and compares.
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
  // The validators check an answer of the core server against the contract.
  // They are an output of their own: one output cannot hold them and the mock API.
  validators: {
    input: "../api/openapi.yaml",
    output: {
      target: `${output}/validators.ts`,
      client: "valibot",
      mode: "single",
      override: {
        valibot: {
          // The app checks what it receives. The core server checks what it is sent.
          generate: { param: false, query: false, header: false, body: false, response: true },
          // The inferred types equal the generated ones under exactOptionalPropertyTypes.
          exactOptional: true,
          // A part of the contract that a validator cannot check fails the generation.
          unsupported: "error",
        },
      },
    },
  },
});
