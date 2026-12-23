import { defineConfig, devices } from "@playwright/test";

import { account, PORT } from "./flows/stack";

const baseURL = `http://127.0.0.1:${String(PORT)}`;

// The flow tests: the browser app as a person meets it, on the real core
// server, PostgreSQL and assessment worker. `make test-flows` runs them.
export default defineConfig({
  testDir: "flows",
  // One account in one database serves a run, so the tests run one after another.
  workers: 1,
  fullyParallel: false,
  // A test passes on its first attempt or fails: a retry hides a test that fails now and then.
  retries: 0,
  forbidOnly: true,
  timeout: 60_000,
  // Room for a slow machine. An expectation that holds passes at once.
  expect: { timeout: 10_000 },
  reporter: "list",
  use: {
    baseURL,
    // One fixed locale: the tests name the elements in English.
    locale: "en",
    colorScheme: "light",
    // Playwright intercepts no request that a service worker answers. A flow test about the copy of the app allows it.
    serviceWorkers: "block",
    // What a failed test leaves in test-results/ for a person to inspect.
    trace: "retain-on-failure",
  },
  // A phone, which the app is designed for first. A wider window has the same behaviour.
  projects: [{ name: "phone", use: { ...devices["Pixel 7"] } }],
  webServer: {
    command: "uv run --locked --all-packages python -m tools.flow_stack",
    cwd: "..",
    env: {
      DOGEAR_FLOW_PORT: String(PORT),
      DOGEAR_FLOW_ACCOUNT: account.name,
      DOGEAR_FLOW_PASSWORD: account.password,
      // The stack ends when this process is gone, also when it had no chance to end the stack.
      DOGEAR_FLOW_OWNER: String(process.pid),
    },
    url: baseURL,
    // A stack that is already there belongs to another run, with another database.
    reuseExistingServer: false,
    timeout: 120_000,
    // Time for the stack to stop its processes and remove its database.
    gracefulShutdown: { signal: "SIGTERM", timeout: 30_000 },
  },
});
