import { expect, test } from "vitest";

import { fakeScheduler } from "../test/fakes";
import { createBackoff } from "./backoff";

function countingTask(): { readonly run: () => void; readonly runs: () => number } {
  let runs = 0;
  return {
    run: () => {
      runs += 1;
    },
    runs: () => runs,
  };
}

test("the first retry waits one second", () => {
  const scheduler = fakeScheduler();
  const task = countingTask();

  createBackoff(scheduler).later(task.run);

  expect(scheduler.delays()).toEqual([1_000]);
  expect(task.runs()).toBe(0);
  scheduler.runNext();
  expect(task.runs()).toBe(1);
});

test("each retry waits twice as long, up to one minute", () => {
  const scheduler = fakeScheduler();
  const backoff = createBackoff(scheduler);
  const delays: number[] = [];

  for (let attempt = 0; attempt < 9; attempt += 1) {
    backoff.later(() => undefined);
    delays.push(...scheduler.delays());
    scheduler.runNext();
  }

  expect(delays).toEqual([1_000, 2_000, 4_000, 8_000, 16_000, 32_000, 60_000, 60_000, 60_000]);
});

test("after a reset the next retry waits one second", () => {
  const scheduler = fakeScheduler();
  const backoff = createBackoff(scheduler);
  backoff.later(() => undefined);
  scheduler.runNext();
  backoff.later(() => undefined);

  backoff.reset();
  backoff.later(() => undefined);

  expect(scheduler.delays()).toEqual([1_000]);
});

test("a cancelled retry does not run", () => {
  const scheduler = fakeScheduler();
  const backoff = createBackoff(scheduler);
  const task = countingTask();
  backoff.later(task.run);

  backoff.cancel();
  scheduler.runNext();

  expect(task.runs()).toBe(0);
});

test("a new retry replaces the one that waits", () => {
  const scheduler = fakeScheduler();
  const backoff = createBackoff(scheduler);
  const first = countingTask();
  const second = countingTask();

  backoff.later(first.run);
  backoff.later(second.run);
  scheduler.runNext();
  scheduler.runNext();

  expect([first.runs(), second.runs()]).toEqual([0, 1]);
});

test("a retry that waits runs at once on demand, and not again after its wait", () => {
  const scheduler = fakeScheduler();
  const backoff = createBackoff(scheduler);
  const task = countingTask();
  backoff.later(task.run);

  backoff.now();

  expect(task.runs()).toBe(1);
  expect(scheduler.delays()).toEqual([]);
});

test("without a retry that waits, nothing runs on demand", () => {
  const scheduler = fakeScheduler();
  const backoff = createBackoff(scheduler);
  const task = countingTask();
  backoff.later(task.run);
  scheduler.runNext();

  backoff.now();

  expect(task.runs()).toBe(1);
});

test("a retry that ran on demand leaves the next wait as it was", () => {
  const scheduler = fakeScheduler();
  const backoff = createBackoff(scheduler);
  const task = countingTask();
  backoff.later(task.run);

  backoff.now();
  backoff.later(task.run);

  expect(scheduler.delays()).toEqual([2_000]);
});
