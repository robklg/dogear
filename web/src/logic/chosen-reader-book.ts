// The book whose screen a parent looks at, as the device keeps it for each account, together with its reader.
import { signal, type ReadonlySignal } from "@preact/signals";

import type { KeyValueStorage } from "./ports";
import { isRecord, isString } from "./shape";
import { readStored, writeStored } from "./stored";

/** Where the browser's storage holds the chosen book of an account. */
export function chosenReaderBookKey(accountId: string): string {
  return `dogear.chosenReaderBook.${accountId}`;
}

interface Choice {
  readonly readerId: string;
  readonly bookId: string;
}

/** The choice with the account that it is of. Both identifiers are null where no book is chosen. */
export interface HeldBookChoice {
  readonly accountId: string;
  readonly readerId: string | null;
  readonly bookId: string | null;
}

export interface ChosenReaderBook {
  /** Null while no account is shown: nothing is known then of a choice. */
  readonly held: ReadonlySignal<HeldBookChoice | null>;
  /** Keep the choice for the account that the device shows. */
  readonly choose: (readerId: string, bookId: string) => void;
}

export interface ChosenReaderBookPorts {
  readonly storage: KeyValueStorage;
  /** The account that the device shows, or null. */
  readonly accountId: ReadonlySignal<string | null>;
}

function choiceOf(data: unknown): Choice | null {
  const { readerId, bookId } = isRecord(data) ? data : {};
  return isString(readerId) && isString(bookId) ? { readerId, bookId } : null;
}

export function createChosenReaderBook({ storage, accountId }: ChosenReaderBookPorts): ChosenReaderBook {
  const held = signal<HeldBookChoice | null>(null);
  accountId.subscribe((account) => {
    if (account === null) {
      held.value = null;
      return;
    }
    const stored = readStored(storage, chosenReaderBookKey(account), "chosenReaderBook", choiceOf);
    held.value = { accountId: account, readerId: null, bookId: null, ...stored };
  });
  return {
    held,
    choose: (readerId, bookId) => {
      const account = accountId.peek();
      if (account !== null) {
        held.value = { accountId: account, readerId, bookId };
        writeStored(storage, chosenReaderBookKey(account), { readerId, bookId });
      }
    },
  };
}
