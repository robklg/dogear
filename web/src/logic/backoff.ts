import type { Scheduler } from "./ports";

export const FIRST_RETRY_MILLISECONDS = 1_000;
export const LONGEST_RETRY_MILLISECONDS = 60_000;

/** Retries of a request to a core server that does not answer, further apart each time. */
export interface Backoff {
  /** Run the task after the current wait. The wait after that is twice as long, up to the cap. */
  later: (task: () => void) => void;
  /** Run the task that waits now: when the network returns. Without one, do nothing. */
  now: () => void;
  /** Drop the retry that waits, and start again from the first wait. */
  reset: () => void;
  /** Drop the retry that waits. */
  cancel: () => void;
}

export function createBackoff(scheduler: Scheduler): Backoff {
  let wait = FIRST_RETRY_MILLISECONDS;
  let waiting: { readonly task: () => void; readonly cancel: () => void } | null = null;

  function cancel(): void {
    waiting?.cancel();
    waiting = null;
  }

  return {
    later(task) {
      cancel();
      const cancelScheduled = scheduler.schedule(() => {
        waiting = null;
        task();
      }, wait);
      waiting = { task, cancel: cancelScheduled };
      wait = Math.min(wait * 2, LONGEST_RETRY_MILLISECONDS);
    },
    now() {
      const task = waiting?.task;
      cancel();
      task?.();
    },
    reset() {
      cancel();
      wait = FIRST_RETRY_MILLISECONDS;
    },
    cancel,
  };
}
