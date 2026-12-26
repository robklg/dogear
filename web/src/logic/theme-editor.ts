import { computed, type ReadonlySignal } from "@preact/signals";

import type { MessageKey } from "../messages";
import { createAccountChange, type AccountChangePorts } from "./account-change";
import type { AccountApi } from "./ports";
import { isTheme } from "./themes";

/** The theme of the signed-in account. */
export interface ThemeEditor {
  /** The theme that holds. Empty for that of the device. */
  readonly chosen: ReadonlySignal<string>;
  /** Whether a change waits for its answer. */
  readonly pending: ReadonlySignal<boolean>;
  /** Why the last change was not made, or null. The choice shows what the core server holds. */
  readonly failure: ReadonlySignal<MessageKey | null>;
  readonly clearFailure: () => void;
  /** An empty text chooses the theme of the device. */
  readonly choose: (value: string) => Promise<void>;
}

export interface ThemeEditorPorts extends AccountChangePorts {
  readonly api: Pick<AccountApi, "setTheme">;
  /** The theme that the core server holds for the account, or null. */
  readonly held: ReadonlySignal<string | null>;
}

export function createThemeEditor({ api, held, ...ports }: ThemeEditorPorts): ThemeEditor {
  const change = createAccountChange(ports);
  const chosen = computed(() => (isTheme(held.value) ? held.value : ""));

  return {
    chosen,
    pending: change.pending,
    failure: change.failure,
    clearFailure: change.clearFailure,
    choose: async (value) => {
      if (change.pending.peek() || value === chosen.peek()) {
        return;
      }
      await change.send(async () => api.setTheme(isTheme(value) ? value : null));
    },
  };
}
