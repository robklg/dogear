// The further themes as the stand-ins for the core server offer them: server/derived (themes.py).
import type { ProblemCode, Theme } from "../api/generated/client.schemas";
import type { OfferedTheme } from "../logic/ports";

const POINTS_OF_A_WEEK = 350;

type ConditionKind = "streak_days" | "finished_books" | "met_challenges";

/** What an account has reached of each condition. */
export type Reached = Readonly<Record<ConditionKind, number>>;

interface Entry {
  readonly theme: Theme;
  readonly price?: number;
  readonly condition?: { readonly kind: ConditionKind; readonly target: number };
}

const FURTHER_THEMES: readonly Entry[] = [
  { theme: "meadow", price: 2 * POINTS_OF_A_WEEK },
  { theme: "deep_sea", price: 4 * POINTS_OF_A_WEEK },
  { theme: "strawberry", price: 6 * POINTS_OF_A_WEEK },
  { theme: "campfire", condition: { kind: "streak_days", target: 30 } },
  { theme: "treasure_map", condition: { kind: "finished_books", target: 5 } },
  { theme: "northern_lights", condition: { kind: "met_challenges", target: 5 } },
];

function isMet({ condition }: Entry, reached: Reached): boolean {
  return condition !== undefined && reached[condition.kind] >= condition.target;
}

/** Whether the account can choose the theme: light and dark, a bought one, or one whose condition is met. */
export function isOwned(theme: string, bought: readonly string[], reached: Reached): boolean {
  const entry = FURTHER_THEMES.find((other) => other.theme === theme);
  return theme === "light" || theme === "dark" || bought.includes(theme) || (entry !== undefined && isMet(entry, reached));
}

/** The further themes as an account is told of them. */
export function offeredThemes(bought: readonly string[], reached: Reached): OfferedTheme[] {
  return FURTHER_THEMES.map(({ theme, price, condition }) => ({
    theme,
    owned: isOwned(theme, bought, reached),
    ...(price === undefined ? {} : { price }),
    ...(condition === undefined ? {} : { condition: { ...condition, reached: reached[condition.kind] } }),
  }));
}

/** Why a purchase is refused, or null. */
export function purchaseRefusal(
  theme: string,
  price: number,
  bought: readonly string[],
  reached: Reached,
  balance: number,
): ProblemCode | null {
  if (isOwned(theme, bought, reached)) {
    return "theme_owned";
  }
  if (FURTHER_THEMES.find((entry) => entry.theme === theme)?.price !== price) {
    return "theme_not_for_sale";
  }
  return balance < price ? "balance_too_low" : null;
}
