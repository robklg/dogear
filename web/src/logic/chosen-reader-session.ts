// The reading session whose screen a parent looks at, as the device keeps it for each account, together with its
// reader.
import { signal, type ReadonlySignal } from "@preact/signals";

import type { KeyValueStorage } from "./ports";
import { isRecord, isString } from "./shape";
import { readStored, writeStored } from "./stored";

/** Where the browser's storage holds the chosen reading session of an account. */
export function chosenReaderSessionKey(accountId: string): string {
  return `dogear.chosenReaderSession.${accountId}`;
}

interface Choice {
  readonly readerId: string;
  readonly readingSessionId: string;
}

/** The choice with the account that it is of. Both identifiers are null where no reading session is chosen. */
export interface HeldSessionChoice {
  readonly accountId: string;
  readonly readerId: string | null;
  readonly readingSessionId: string | null;
}

export interface ChosenReaderSession {
  /** Null while no account is shown: nothing is known then of a choice. */
  readonly held: ReadonlySignal<HeldSessionChoice | null>;
  /** Keep the choice for the account that the device shows. */
  readonly choose: (readerId: string, readingSessionId: string) => void;
}

export interface ChosenReaderSessionPorts {
  readonly storage: KeyValueStorage;
  /** The account that the device shows, or null. */
  readonly accountId: ReadonlySignal<string | null>;
}

function choiceOf(data: unknown): Choice | null {
  const { readerId, readingSessionId } = isRecord(data) ? data : {};
  return isString(readerId) && isString(readingSessionId) ? { readerId, readingSessionId } : null;
}

export function createChosenReaderSession({ storage, accountId }: ChosenReaderSessionPorts): ChosenReaderSession {
  const held = signal<HeldSessionChoice | null>(null);
  accountId.subscribe((account) => {
    if (account === null) {
      held.value = null;
      return;
    }
    const stored = readStored(storage, chosenReaderSessionKey(account), "chosenReaderSession", choiceOf);
    held.value = { accountId: account, readerId: null, readingSessionId: null, ...stored };
  });
  return {
    held,
    choose: (readerId, readingSessionId) => {
      const account = accountId.peek();
      if (account !== null) {
        held.value = { accountId: account, readerId, readingSessionId };
        writeStored(storage, chosenReaderSessionKey(account), { readerId, readingSessionId });
      }
    },
  };
}
