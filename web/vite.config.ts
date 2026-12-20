import { defineConfig } from "vitest/config";

// The core server, as `make run` starts it. A run of the flow tests names its own.
const coreServer = process.env["DOGEAR_CORE_SERVER_URL"] ?? "http://localhost:8000";

export default defineConfig({
  // `vite preview`, which serves the built app to the flow tests, uses the same proxy.
  server: { proxy: { "/api": coreServer } },
  test: {
    // The flow tests under flows/ are Playwright's.
    dir: "src",
    environment: "jsdom",
    setupFiles: ["src/test/setup.ts"],
    // Tests are hermetic: random order, no state carried from one test to the next.
    sequence: { shuffle: true },
    restoreMocks: true,
    unstubGlobals: true,
  },
});
