// A tier decides what a reader is asked. The core server derives the tier of an
// account; this is the one place in the app for what a tier asks.

/** The tiers of an account, the lowest first, as the HTTP contract lists them. */
export const tiers = ["starter", "explorer", "navigator"] as const;

export type Tier = (typeof tiers)[number];

export function isTier(value: unknown): value is Tier {
  return tiers.some((tier) => tier === value);
}

/** Whether a reader of the tier has to write a summary to hand in. */
export function asksSummary(tier: Tier): boolean {
  return tier === "navigator";
}

/** The tiers that raise a reader of the tier of their age. */
export function tiersAbove(tier: Tier): readonly Tier[] {
  return tiers.slice(tiers.indexOf(tier) + 1);
}
