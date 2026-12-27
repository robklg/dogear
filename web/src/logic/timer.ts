// The time of the timer of a reading session: the sum of its reading intervals,
// without the pauses between them.
import type { ReadingInterval } from "./ports";

/** The time between two reading intervals of one reading session. */
export interface Pause {
  readonly stoppedAt: string;
  readonly resumedAt: string;
}

/** The moments of a timer. It runs while there is no last stop. */
export interface Moments {
  readonly startedAt: string;
  readonly stoppedAt?: string | null;
  readonly pauses?: readonly Pause[];
}

/** The reading intervals of a timer, in order. Only the last one can lack a stop. */
export function intervalsOf({ startedAt, stoppedAt = null, pauses = [] }: Moments): readonly ReadingInterval[] {
  const starts = [startedAt, ...pauses.map(({ resumedAt }) => resumedAt)];
  const stops = [...pauses.map((pause) => pause.stoppedAt), ...(stoppedAt === null ? [] : [stoppedAt])];
  return starts.map((start, nth) => {
    const stop = stops[nth];
    return stop === undefined ? { startedAt: start } : { startedAt: start, stoppedAt: stop };
  });
}

/** The pauses between these intervals. */
export function pausesOf(intervals: readonly ReadingInterval[]): readonly Pause[] {
  return intervals.slice(1).map((interval, nth) => ({
    stoppedAt: intervals[nth]?.stoppedAt ?? interval.startedAt,
    resumedAt: interval.startedAt,
  }));
}

/** The time of these intervals. A running one counts up to `now`, and without it for nothing. */
export function timerOf(intervals: readonly ReadingInterval[], now?: number): number {
  return intervals.reduce((sum, { startedAt, stoppedAt }) => {
    const start = Date.parse(startedAt);
    const end = stoppedAt === undefined ? (now ?? start) : Date.parse(stoppedAt);
    return sum + Math.max(0, end - start);
  }, 0);
}

export function timerMilliseconds(moments: Moments, now?: number): number {
  return timerOf(intervalsOf(moments), now);
}
