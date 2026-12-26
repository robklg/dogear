import type { JSX } from "preact";

import type { SettingId, Settings } from "../logic";
import { messages } from "../messages";
import { AppLanguage } from "./AppLanguage";
import { BookLanguages } from "./BookLanguages";
import { Goals } from "./Goals";
import { Theme } from "./Theme";

// One entry per setting of `logic/settings.ts`, so a new one cannot be left out.
const controls: Readonly<Record<SettingId, (props: { readonly settings: Settings }) => JSX.Element>> = {
  appLanguage: ({ settings }) => <AppLanguage editor={settings.appLanguage} />,
  bookLanguages: ({ settings }) => (
    <BookLanguages editor={settings.bookLanguages} title={messages.value.bookLanguagesTitle} level={2} />
  ),
  theme: ({ settings }) => <Theme editor={settings.theme} />,
  goals: ({ settings }) => <Goals editor={settings.goals} />,
};

/** One setting of the signed-in account, as the account screen and the onboarding show it. */
export function Setting({ id, settings }: { readonly id: SettingId; readonly settings: Settings }): JSX.Element {
  const Control = controls[id];
  return <Control settings={settings} />;
}
