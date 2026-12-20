import type { Scheduler } from "./ports";

export const FIRST_RETRY_MILLISECONDS = 1_000;
export const LONGEST_RETRY_MILLISECONDS = 60_000;

/** Retries of a request to a core server that does not answer, further apart each time. */
export interface Backoff {
  /** Run the task after the current wait. The wait after that is twice as long, up to the cap. */
  later(task: () => void): void;
  /** Drop the retry that waits, and start again from the first wait. */
  reset(): void;
  /** Drop the retry that waits. */
  cancel(): void;
}

export function createBackoff(scheduler: Scheduler): Backoff {
  let wait = FIRST_RETRY_MILLISECONDS;
  let cancelWaiting: (() => void) | null = null;

  function cancel(): void {
    cancelWaiting?.();
    cancelWaiting = null;
  }

  return {
    later(task) {
      cancel();
      cancelWaiting = scheduler.schedule(() => {
        cancelWaiting = null;
        task();
      }, wait);
      wait = Math.min(wait * 2, LONGEST_RETRY_MILLISECONDS);
    },
    reset() {
      cancel();
      wait = FIRST_RETRY_MILLISECONDS;
    },
    cancel,
  };
}
