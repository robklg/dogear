import { defineConfig } from "vitest/config";

export default defineConfig({
  server: {
    // The core server, as `make run` starts it.
    proxy: { "/api": "http://localhost:8000" },
  },
  test: {
    environment: "jsdom",
    setupFiles: ["src/test/setup.ts"],
    // Tests are hermetic: random order, no state carried from one test to the next.
    sequence: { shuffle: true },
    restoreMocks: true,
    unstubGlobals: true,
  },
});
