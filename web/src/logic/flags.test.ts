import { expect, test } from "vitest";

import { flagOf } from "./flags";

test("SCREEN-016 a language shows the flag of the region where it is most spoken", () => {
  expect(flagOf("nl")).toBe("🇳🇱");
  expect(flagOf("en")).toBe("🇺🇸");
});

test("SCREEN-016 a code without a region, or that is no code, shows itself in capitals", () => {
  expect(flagOf("zz")).toBe("ZZ");
  expect(flagOf("not a code")).toBe("NOT A CODE");
});
