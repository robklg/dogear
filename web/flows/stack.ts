// What the flow tests and the stack that serves them agree on. The stack is
// started by playwright.config.ts and run by tools/flow_stack.py.

/** The port of the browser app. The core server and the worker take the next two, so `make run` keeps its own. */
export const PORT = 8200;

/** The one account of the database that a run creates. */
export const account = { name: "Bookworm", password: "correct horse battery staple" } as const;
