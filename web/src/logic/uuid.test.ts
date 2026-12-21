import { expect, test } from "vitest";

import { uuidSource, type RandomSource } from "./uuid";

const VERSION_4 = /^[0-9a-f]{8}-[0-9a-f]{4}-4[0-9a-f]{3}-[89ab][0-9a-f]{3}-[0-9a-f]{12}$/;

/** The crypto of a page that the browser does not serve over HTTPS or from localhost: it has no randomUUID. */
function insecureCrypto(fill: (bytes: Uint8Array<ArrayBuffer>) => void): RandomSource {
  const random: RandomSource = {
    // The browser throws when a method of crypto is called on another object.
    getRandomValues(bytes) {
      if (this !== random) {
        throw new TypeError("Illegal invocation");
      }
      fill(bytes);
      return bytes;
    },
  };
  return random;
}

test("an identifier comes from randomUUID where the browser offers it", () => {
  const random: RandomSource = {
    randomUUID() {
      if (this !== random) {
        throw new TypeError("Illegal invocation");
      }
      return "018f4e9b-1a2b-4c3d-9e4f-5a6b7c8d9e0f";
    },
    getRandomValues: () => {
      throw new Error("Not called where randomUUID exists.");
    },
  };

  expect(uuidSource(random)()).toBe("018f4e9b-1a2b-4c3d-9e4f-5a6b7c8d9e0f");
});

test("without randomUUID an identifier is a version 4 UUID of random bytes", () => {
  const counting = insecureCrypto((bytes) => {
    bytes.forEach((_byte, index) => {
      bytes[index] = index;
    });
  });
  const ones = insecureCrypto((bytes) => {
    bytes.fill(0xff);
  });

  expect(uuidSource(counting)()).toBe("00010203-0405-4607-8809-0a0b0c0d0e0f");
  expect(uuidSource(ones)()).toBe("ffffffff-ffff-4fff-bfff-ffffffffffff");
});

test("without randomUUID each identifier is another version 4 UUID", () => {
  const newId = uuidSource(
    insecureCrypto((bytes) => {
      crypto.getRandomValues(bytes);
    }),
  );

  const ids = [newId(), newId(), newId()];

  expect(new Set(ids).size).toBe(3);
  for (const id of ids) {
    expect(id).toMatch(VERSION_4);
  }
});
