// The number of reading sessions of the moving average that the account on the device chose (DEVICE-018). The
// statistics of the account and the graphs of a reader share it.
import { signal, type ReadonlySignal } from "@preact/signals";

import { averageChoices, DEFAULT_AVERAGE } from "./averages";
import type { KeyValueStorage } from "./ports";
import { keepAverage, storedAverage } from "./stored-average";

// The functions are properties, so a component can pass one on as a handler.
export interface AverageChoice {
  readonly count: ReadonlySignal<number>;
  readonly choose: (count: string) => void;
}

export interface AverageChoicePorts {
  readonly storage: KeyValueStorage;
  /** The account that the device shows, or null. */
  readonly accountId: ReadonlySignal<string | null>;
}

export function createAverageChoice({ storage, accountId }: AverageChoicePorts): AverageChoice {
  const count = signal(DEFAULT_AVERAGE);
  accountId.subscribe((account) => {
    count.value = account === null ? DEFAULT_AVERAGE : storedAverage(storage, account);
  });
  return {
    count,
    choose: (choice) => {
      const chosen = Number(choice);
      const account = accountId.peek();
      if (account !== null && averageChoices.includes(chosen)) {
        count.value = chosen;
        keepAverage(storage, account, chosen);
      }
    },
  };
}
