// The colours in which an account can see the app. Without one, the device decides.
import type { MessageKey } from "../messages";

export const themes = [
  { value: "light", label: "themeLight" },
  { value: "dark", label: "themeDark" },
] as const satisfies readonly { readonly value: string; readonly label: MessageKey }[];

export type Theme = (typeof themes)[number]["value"];

export function isTheme(value: unknown): value is Theme {
  return themes.some((theme) => theme.value === value);
}
