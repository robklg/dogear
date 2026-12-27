// The moving average of a graph and the noise rule, and the one place of their
// numbers.

/** A line starts once this many values count (STAT-006). */
export const FEWEST_OF_A_POINT = 5;
/** A change is named only between two stretches of at least this many values (STAT-007). */
export const FEWEST_COMPARED = 10;
export const LEAST_CHANGE = 5;
export const STANDARD_ERRORS = 3;
export const averageChoices: readonly number[] = [10, 20, 30, 50];
export const DEFAULT_AVERAGE = 30;

export type Change = "up" | "down" | "none" | { readonly needed: number };

function mean(values: readonly number[]): number {
  return values.reduce((sum, value) => sum + value, 0) / values.length;
}

/** The sample variance. */
function variance(values: readonly number[]): number {
  const average = mean(values);
  return values.reduce((sum, value) => sum + (value - average) ** 2, 0) / (values.length - 1);
}

/** At each value, the average of the last `count` up to it, and of all while there are fewer. Null before the fifth. */
export function movingAverages(values: readonly number[], count: number): readonly (number | null)[] {
  return values.map((_, nth) =>
    nth + 1 < FEWEST_OF_A_POINT ? null : mean(values.slice(Math.max(0, nth + 1 - count), nth + 1)),
  );
}

/**
 * Whether the values, in order, changed from their start to their end by more
 * than their noise: the first and the last are compared, as many as the average
 * takes and at most half.
 */
export function changeOf(values: readonly number[], count: number): Change {
  const compared = Math.min(count, Math.floor(values.length / 2));
  if (compared < FEWEST_COMPARED) {
    return { needed: 2 * FEWEST_COMPARED };
  }
  const first = values.slice(0, compared);
  const last = values.slice(-compared);
  const difference = mean(last) - mean(first);
  const standardError = Math.sqrt((variance(first) + variance(last)) / compared);
  if (Math.abs(difference) < LEAST_CHANGE || Math.abs(difference) <= STANDARD_ERRORS * standardError) {
    return "none";
  }
  return difference > 0 ? "up" : "down";
}
