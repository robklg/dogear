// How much a summary may still hold. The core server decides on a summary
// (SUM-001). The app counts as it does, so that a reader learns of the limit
// while they write. A test in tools/tests keeps the two limits equal.

export const SUMMARY_MAX_LENGTH = 4000;
const NEAR_THE_LIMIT = 500;

export type SummaryRoom =
  | { readonly kind: "left"; readonly count: number }
  | { readonly kind: "tooMany"; readonly count: number };

// The core server counts code points, without the space around the text.
function lengthOf(text: string): number {
  return Array.from(text.trim()).length;
}

/** Whether the text can be handed in: within the limit, and not blank unless it may be left out. */
export function canHandIn(text: string, mayBeBlank = false): boolean {
  const length = lengthOf(text);
  return (length > 0 || mayBeBlank) && length <= SUMMARY_MAX_LENGTH;
}

/** How many characters are left or too many, or null while the limit is far. */
export function roomFor(text: string): SummaryRoom | null {
  const left = SUMMARY_MAX_LENGTH - lengthOf(text);
  if (left > NEAR_THE_LIMIT) {
    return null;
  }
  return left < 0 ? { kind: "tooMany", count: -left } : { kind: "left", count: left };
}
