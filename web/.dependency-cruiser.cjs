// Import rules of the browser app. Each rule states its reason in its comment.
/** @type {import("dependency-cruiser").IConfiguration} */
module.exports = {
  forbidden: [
    {
      name: "logic-is-pure",
      comment:
        "Logic is tested without rendering and without a network. It imports only signals, the message keys and the list of ISO 639-1 codes.",
      severity: "error",
      from: { path: "^src/logic/", pathNot: "\\.test\\.ts$" },
      to: { pathNot: ["^src/logic/", "^src/messages/", "node_modules/@preact/signals", "node_modules/iso-639-1"] },
    },
    {
      name: "one-door-to-the-logic",
      comment:
        "A component imports the logic from src/logic/index.ts only. Export what the component needs there, or give it to the component as a signal of the logic.",
      severity: "error",
      from: { path: "^src/components/" },
      to: { path: "^src/logic/", pathNot: "^src/logic/index\\.ts$" },
    },
    {
      name: "one-door-to-the-http-contract",
      comment:
        "Only src/api calls the generated client, so a change of the contract surfaces in one place.",
      severity: "error",
      from: { pathNot: ["^src/api/", "^src/mock/", "^src/test/"] },
      to: { path: "^src/api/generated/" },
    },
    {
      name: "mock-api-stays-out-of-the-app",
      comment: "The mock API is loaded on request by main.tsx and by tests, never by the app itself.",
      severity: "error",
      from: {
        pathNot: ["^src/mock/", "^src/test/", "^src/api/generated/", "^src/main\\.tsx$", "\\.test\\.tsx?$"],
      },
      to: { path: ["^src/mock/", "^src/test/", "node_modules/msw"] },
    },
    {
      name: "no-circular",
      comment: "A cycle hides which part depends on which.",
      severity: "error",
      from: {},
      to: { circular: true },
    },
  ],
  options: {
    doNotFollow: { path: "node_modules" },
    tsConfig: { fileName: "tsconfig.json" },
    tsPreCompilationDeps: true,
  },
};
