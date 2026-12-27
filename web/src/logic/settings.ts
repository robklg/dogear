// The settings of an account: what the account screen and the onboarding show.
// A new setting is one new entry here, with its editor and its question.
import { computed, type ReadonlySignal } from "@preact/signals";

import type { MessageKey } from "../messages";
import { createAppLanguageEditor, type AppLanguageEditor } from "./app-language";
import { createBookLanguagesEditor, type BookLanguagesEditor } from "./book-languages";
import { createGoalsEditor, type GoalsEditor } from "./goals-editor";
import type { LanguageCode } from "./languages";
import type { Account, AccountApi } from "./ports";
import type { ChangedValue, SignIn } from "./sign-in";
import { createThemeEditor, type ThemeEditor } from "./theme-editor";
import type { Theme } from "./themes";

// The goals stand last: a reader without a goal gets the onboarding, so a
// reload after the goal was saved has skipped no setting.
export const settingIds = ["appLanguage", "bookLanguages", "theme", "goals"] as const;

export type SettingId = (typeof settingIds)[number];

/** The title of the step of each setting in the onboarding. */
export const settingQuestions: Readonly<Record<SettingId, MessageKey>> = {
  appLanguage: "askAppLanguage",
  bookLanguages: "askBookLanguages",
  theme: "askTheme",
  goals: "askGoals",
};

interface Editors {
  readonly appLanguage: AppLanguageEditor;
  readonly bookLanguages: BookLanguagesEditor;
  readonly theme: ThemeEditor;
  readonly goals: GoalsEditor;
}

/** What every setting tells: whether a change waits for its answer, and why the last one was not made. */
interface Setting {
  readonly pending: ReadonlySignal<boolean>;
  readonly failure: ReadonlySignal<MessageKey | null>;
  readonly clearFailure: () => void;
}

/** The editor of each setting of the signed-in account. */
export type Settings = { readonly [Id in SettingId]: Editors[Id] & Setting };

export interface SettingsPorts {
  readonly api: Pick<AccountApi, "setAppLanguage" | "setBookLanguages" | "setTheme" | "setGoals">;
  /** The account whose values the device shows, or null. */
  readonly account: ReadonlySignal<Account | null>;
  /** The account that the editors change, or null while no account is signed in. */
  readonly accountId: () => string | null;
  /** The language of the app, which stands for an account without book languages. */
  readonly fallback: ReadonlySignal<LanguageCode>;
  /** The further themes that the device knows the account to own. Without it, none. */
  readonly ownedThemes?: ReadonlySignal<readonly Theme[]>;
  readonly onConfirmed: SignIn["accountChanged"];
  /** Called when the core server answers a request with "not signed in". */
  readonly onNotSignedIn: () => void;
}

export function createSettings(ports: SettingsPorts): Settings {
  const { api, account, accountId, fallback, onConfirmed, onNotSignedIn } = ports;
  const changeOf = (value: ChangedValue) => ({
    accountId,
    onConfirmed: (changed: Account) => {
      onConfirmed(changed, value);
    },
    onNotSignedIn,
  });

  return {
    appLanguage: createAppLanguageEditor({
      api,
      held: computed(() => account.value?.appLanguage ?? null),
      ...changeOf("appLanguage"),
    }),
    bookLanguages: createBookLanguagesEditor({
      api,
      held: computed(() => account.value?.bookLanguages ?? []),
      fallback,
      ...changeOf("bookLanguages"),
    }),
    theme: createThemeEditor({
      api,
      held: computed(() => account.value?.theme ?? null),
      ...(ports.ownedThemes === undefined ? {} : { owned: ports.ownedThemes }),
      ...changeOf("theme"),
    }),
    goals: createGoalsEditor({ api, held: computed(() => account.value?.goals ?? []), ...changeOf("goals") }),
  };
}
