import { readFileSync } from "node:fs";
import { defineConfig } from "vitest/config";

import { serviceWorker } from "./service-worker-plugin";

// The core server, as `make run` starts it. A run of the flow tests names its own.
const coreServer = process.env["DOGEAR_CORE_SERVER_URL"] ?? "http://localhost:8000";

// `make run-lan` names the directory of the certificate. A phone opens the
// camera only over HTTPS, and reaches the app only when it listens on every interface.
const lanTlsDir = process.env["DOGEAR_LAN_TLS_DIR"];
const lan = lanTlsDir
  ? {
      host: true,
      // Vite refuses a host name it does not know; the phone uses the computer's name on the network.
      allowedHosts: [".local"],
      https: {
        cert: readFileSync(`${lanTlsDir}/cert.pem`),
        key: readFileSync(`${lanTlsDir}/key.pem`),
      },
    }
  : {};

export default defineConfig({
  plugins: [serviceWorker()],
  // `vite preview`, which serves the built app to the flow tests, uses the same proxy.
  server: { proxy: { "/api": coreServer }, ...lan },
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
