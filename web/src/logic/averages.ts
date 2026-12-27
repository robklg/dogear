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

/** Whether two stretches of values of the same length differ by more than their noise (STAT-007). */
function compare(first: readonly number[], last: readonly number[]): Change {
  if (first.length < FEWEST_COMPARED) {
    return { needed: 2 * FEWEST_COMPARED };
  }
  const difference = mean(last) - mean(first);
  const standardError = Math.sqrt((variance(first) + variance(last)) / first.length);
  if (Math.abs(difference) < LEAST_CHANGE || Math.abs(difference) <= STANDARD_ERRORS * standardError) {
    return "none";
  }
  return difference > 0 ? "up" : "down";
}

/** The first and the last `length` of the values. */
function ends(values: readonly number[], length: number): readonly [readonly number[], readonly number[]] {
  return [values.slice(0, length), values.slice(values.length - length)];
}

/**
 * Whether the values, in order, changed from their start to their end by more
 * than their noise: the first and the last are compared, as many as the average
 * takes and at most half.
 */
export function changeOf(values: readonly number[], count: number): Change {
  return compare(...ends(values, Math.min(count, Math.floor(values.length / 2))));
}

export interface Halves {
  readonly change: Change;
  /** The average of the first half, and that of the last. */
  readonly first: number;
  readonly last: number;
}

/** The same between the two halves of the values. The middle one of an odd number is in neither. */
export function halvesOf(values: readonly number[]): Halves {
  const [first, last] = ends(values, Math.floor(values.length / 2));
  return { change: compare(first, last), first: mean(first), last: mean(last) };
}
