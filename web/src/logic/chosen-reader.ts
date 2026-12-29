// The reader whose screens a parent looks at, as the device keeps it for each account.
import { signal, type ReadonlySignal } from "@preact/signals";

import type { KeyValueStorage } from "./ports";
import { isRecord, isString } from "./shape";
import { readStored, writeStored } from "./stored";

/** Where the browser's storage holds the chosen reader of an account. */
export function chosenReaderKey(accountId: string): string {
  return `dogear.chosenReader.${accountId}`;
}

/** The choice together with the account that it is of, so a choice of another account is never taken for one. */
export interface HeldChoice {
  readonly accountId: string;
  /** The identifier of the chosen account, or null where none is chosen. */
  readonly readerId: string | null;
}

export interface ChosenReader {
  /** Null while no account is shown: nothing is known then of a choice. */
  readonly held: ReadonlySignal<HeldChoice | null>;
  /** Keep the choice for the account that the device shows. */
  readonly choose: (readerId: string) => void;
}

export interface ChosenReaderPorts {
  readonly storage: KeyValueStorage;
  /** The account that the device shows, or null. */
  readonly accountId: ReadonlySignal<string | null>;
}

function readerIdOf(data: unknown): string | null {
  const readerId = isRecord(data) ? data["readerId"] : undefined;
  return isString(readerId) ? readerId : null;
}

export function createChosenReader({ storage, accountId }: ChosenReaderPorts): ChosenReader {
  const held = signal<HeldChoice | null>(null);
  accountId.subscribe((account) => {
    held.value =
      account === null
        ? null
        : { accountId: account, readerId: readStored(storage, chosenReaderKey(account), "chosenReader", readerIdOf) };
  });
  return {
    held,
    choose: (readerId) => {
      const account = accountId.peek();
      if (account !== null) {
        held.value = { accountId: account, readerId };
        writeStored(storage, chosenReaderKey(account), { readerId });
      }
    },
  };
}
