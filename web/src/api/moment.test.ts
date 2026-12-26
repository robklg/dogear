import { expect, test } from "vitest";

import { withOffset } from "./moment";

test.each([
  ["2026-03-14T16:00:00.000Z", 60, "2026-03-14T17:00:00.000+01:00"],
  ["2026-03-14T03:00:00.000Z", -300, "2026-03-13T22:00:00.000-05:00"],
  ["2026-03-14T22:00:00.000Z", 330, "2026-03-15T03:30:00.000+05:30"],
  ["2026-03-14T16:00:00.000Z", 0, "2026-03-14T16:00:00.000+00:00"],
] as const)("SES-015 %s at %i minutes from UTC is written as %s, the same moment", (moment, offset, written) => {
  expect(withOffset(moment, offset)).toBe(written);
  expect(Date.parse(written)).toBe(Date.parse(moment));
});
