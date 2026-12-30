import { expect, test } from "vitest";

import { asksSummary, canAskSummary, canSkipSummary, tiers } from "./tiers";

test.each([
  ["starter", false],
  ["explorer", true],
  ["navigator", true],
] as const)("SCREEN-031 the tier %s asks a summary with the goal comprehension: %s", (tier, asked) => {
  expect(asksSummary(tier, ["comprehension"])).toBe(asked);
  expect(asksSummary(tier, ["vocabulary", "comprehension"])).toBe(asked);
  expect(canAskSummary(tier)).toBe(asked);
});

test.each(tiers)("SCREEN-031 the tier %s asks no summary without the goal comprehension", (tier) => {
  expect(asksSummary(tier, [])).toBe(false);
  expect(asksSummary(tier, ["vocabulary", "reading_speed"])).toBe(false);
});

test("SCREEN-106 only the tier explorer can skip a summary", () => {
  expect(tiers.filter(canSkipSummary)).toEqual(["explorer"]);
});
