// Identifiers that the browser app chooses, such as that of a reading session.
import type { UuidSource } from "./ports";

/**
 * The part of the browser's `crypto` that makes identifiers. The browser
 * offers `randomUUID` only in a secure context: over HTTPS or on localhost.
 * Over plain HTTP on a home network it is absent, and `getRandomValues` is there.
 */
export interface RandomSource {
  readonly randomUUID?: () => string;
  readonly getRandomValues: (bytes: Uint8Array<ArrayBuffer>) => Uint8Array<ArrayBuffer>;
}

const UUID_BYTES = 16;

function hex(bytes: Uint8Array, start: number, end: number): string {
  return Array.from(bytes.subarray(start, end), (byte) => byte.toString(16).padStart(2, "0")).join("");
}

/** A version 4 UUID, as RFC 9562 forms it from random bytes. */
function version4(random: RandomSource): string {
  // A method of crypto is called on crypto: the browser refuses another `this`.
  const bytes = random.getRandomValues(new Uint8Array(UUID_BYTES));
  bytes[6] = ((bytes[6] ?? 0) & 0x0f) | 0x40;
  bytes[8] = ((bytes[8] ?? 0) & 0x3f) | 0x80;
  return [hex(bytes, 0, 4), hex(bytes, 4, 6), hex(bytes, 6, 8), hex(bytes, 8, 10), hex(bytes, 10, 16)].join("-");
}

/** Identifiers from `randomUUID` where the browser offers it, and from random bytes where it does not. */
export function uuidSource(random: RandomSource): UuidSource {
  return () => (random.randomUUID === undefined ? version4(random) : random.randomUUID());
}
