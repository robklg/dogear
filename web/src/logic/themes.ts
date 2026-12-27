// The colours in which an account can see the app. Without one, the device decides.
import type { MessageKey } from "../messages";

/** In the order in which the app offers them. Each further one has a stylesheet in src/themes/. */
export const themes = [
  { value: "light", label: "themeLight" },
  { value: "dark", label: "themeDark" },
  { value: "meadow", label: "themeMeadow" },
  { value: "deep_sea", label: "themeDeepSea" },
  { value: "strawberry", label: "themeStrawberry" },
  { value: "campfire", label: "themeCampfire" },
  { value: "treasure_map", label: "themeTreasureMap" },
  { value: "northern_lights", label: "themeNorthernLights" },
] as const satisfies readonly { readonly value: string; readonly label: MessageKey }[];

export type Theme = (typeof themes)[number]["value"];

/** The themes that belong to every account. Every other one is bought or earned. */
export const freeThemes: readonly Theme[] = ["light", "dark"];

export function isTheme(value: unknown): value is Theme {
  return themes.some((theme) => theme.value === value);
}

export function labelOfTheme(theme: Theme): MessageKey {
  return themes.find(({ value }) => value === theme)?.label ?? "themeLight";
}
