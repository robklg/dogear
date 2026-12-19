import { signal, type ReadonlySignal } from "@preact/signals";

import type { MessageKey } from "../messages";

export type ServerState = "checking" | "ready" | "unreachable";

export interface ServerStatus {
  readonly state: ReadonlySignal<ServerState>;
  /** Ask the core server whether it can serve requests, and record the answer. */
  check(isHealthy: () => Promise<boolean>): Promise<void>;
}

export function createServerStatus(): ServerStatus {
  const state = signal<ServerState>("checking");
  return {
    state,
    async check(isHealthy) {
      state.value = "checking";
      state.value = (await isHealthy()) ? "ready" : "unreachable";
    },
  };
}

export const serverStateMessage: Readonly<Record<ServerState, MessageKey>> = {
  checking: "serverChecking",
  ready: "serverReady",
  unreachable: "serverUnreachable",
};
