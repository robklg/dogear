import { expect, test } from "vitest";

import { asksSummary, canAskSummary, tiers, tiersAbove } from "./tiers";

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

test("SCREEN-032 a parent is offered only the tiers above that of the age", () => {
  expect(tiers.map((tier) => [tier, tiersAbove(tier)])).toEqual([
    ["starter", ["explorer", "navigator"]],
    ["explorer", ["navigator"]],
    ["navigator", []],
  ]);
});
