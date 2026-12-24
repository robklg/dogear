import { expect, test } from "vitest";

import { asksSummary, tiers, tiersAbove } from "./tiers";

test.each([
  ["starter", false],
  ["explorer", false],
  ["navigator", true],
] as const)("SCREEN-031 the tier %s asks a summary: %s", (tier, asked) => {
  expect(asksSummary(tier)).toBe(asked);
});

test("SCREEN-032 a parent is offered only the tiers above that of the age", () => {
  expect(tiers.map((tier) => [tier, tiersAbove(tier)])).toEqual([
    ["starter", ["explorer", "navigator"]],
    ["explorer", ["navigator"]],
    ["navigator", []],
  ]);
});
