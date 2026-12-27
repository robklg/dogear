import { computed, type ReadonlySignal } from "@preact/signals";

import type { MessageKey } from "../messages";
import { createAccountChange, type AccountChangePorts } from "./account-change";
import type { AccountApi } from "./ports";
import { freeThemes, isTheme, themes, type Theme } from "./themes";

/** The theme of the signed-in account. */
export interface ThemeEditor {
  /** The theme that holds. Empty for that of the device. */
  readonly chosen: ReadonlySignal<string>;
  /** The themes to choose from: light, dark, each owned one and the chosen one, in the order of the list. */
  readonly options: ReadonlySignal<readonly Theme[]>;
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
  /** The further themes that the device knows the account to own. Without it, none. */
  readonly owned?: ReadonlySignal<readonly Theme[]>;
}

export function createThemeEditor({ api, held, owned, ...ports }: ThemeEditorPorts): ThemeEditor {
  const change = createAccountChange(ports);
  const chosen = computed(() => (isTheme(held.value) ? held.value : ""));
  const options = computed(() => {
    const own = owned?.value ?? [];
    return themes
      .map(({ value }) => value)
      .filter((theme) => freeThemes.includes(theme) || own.includes(theme) || theme === chosen.value);
  });

  return {
    chosen,
    options,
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
