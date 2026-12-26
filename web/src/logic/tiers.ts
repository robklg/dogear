// A tier decides how a reader is asked and whether a summary can be asked. The
// core server derives the tier of an account; this is the one place in the app
// for what a tier means here.
import type { Skill } from "./skills";

/** The tiers of an account, the lowest first, as the HTTP contract lists them. */
export const tiers = ["starter", "explorer", "navigator"] as const;

export type Tier = (typeof tiers)[number];

export function isTier(value: unknown): value is Tier {
  return tiers.some((tier) => tier === value);
}

/** Whether a reader of the tier can be asked for a summary. */
export function canAskSummary(tier: Tier): boolean {
  return tier !== "starter";
}

/** Whether a reader of the tier has to write a summary to hand in a reading session with these goals. */
export function asksSummary(tier: Tier, goals: readonly Skill[]): boolean {
  return canAskSummary(tier) && goals.includes("comprehension");
}

/** The tiers that raise a reader of the tier of their age. */
export function tiersAbove(tier: Tier): readonly Tier[] {
  return tiers.slice(tiers.indexOf(tier) + 1);
}
