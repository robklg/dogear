import { signal, type ReadonlySignal } from "@preact/signals";

import { createBackoff } from "./backoff";
import { isLanguageCode } from "./languages";
import {
  isRole,
  type Account,
  type AccountApi,
  type Answer,
  type Credentials,
  type KeyValueStorage,
  type Scheduler,
} from "./ports";
import { isRecord, isString } from "./shape";
import { isTier } from "./tiers";
import { readStored, removeStored, writeStored } from "./stored";

export type SignInState =
  /** The core server has not said who is signed in. `lastAccount` signed in on this device before. */
  | { readonly kind: "unknown"; readonly lastAccount: Account | null }
  | { readonly kind: "signedOut" }
  | { readonly kind: "signedIn"; readonly account: Account };

// The functions are properties, so a component can pass one on as a handler.
export interface SignIn {
  readonly state: ReadonlySignal<SignInState>;
  /** Whether the core server left the last check unanswered, so the state is still unknown. */
  readonly unanswered: ReadonlySignal<boolean>;
  /** Ask the core server who is signed in. While it gives no answer, the question is repeated. */
  readonly check: () => Promise<void>;
  readonly signIn: (credentials: Credentials) => Promise<Answer<Account>>;
  readonly signOut: () => Promise<Answer<unknown>>;
  /**
   * Take over what one change made of the account that is signed in. The answer
   * of a change can be older than that of another, so only its own value counts.
   */
  readonly accountChanged: (account: Account, changed: ChangedValue) => void;
  /** Record that the core server answered a request with "not signed in". */
  readonly expire: () => void;
  /**
   * Take over the account that another tab stored. No account counts as signed
   * in until the core server has said whose sign-in the browser holds.
   */
  readonly reload: () => Promise<void>;
}

export interface SignInPorts {
  readonly api: AccountApi;
  readonly storage: KeyValueStorage;
  readonly scheduler: Scheduler;
}

/** Where the browser's storage holds the account that signed in last on this device. */
export const ACCOUNT_KEY = "dogear.account";

function accountOf(value: unknown): Account | null {
  if (!isRecord(value)) {
    return null;
  }
  // An account that an earlier version stored has no book languages, no tier and no goals.
  const { id, name, role, bookLanguages = [], tier = "navigator", goals = [], theme, appLanguage, photosKeptDays } = value;
  if (!isString(id) || !isString(name) || !isRole(role) || !Array.isArray(bookLanguages) || !isTier(tier)) {
    return null;
  }
  const codes: unknown[] = bookLanguages;
  if (!codes.every(isLanguageCode) || (appLanguage !== undefined && !isLanguageCode(appLanguage))) {
    return null;
  }
  // A skill or a theme that this version does not know stays: what reads them skips it.
  if (!Array.isArray(goals) || (theme !== undefined && !isString(theme))) {
    return null;
  }
  const chosen: unknown[] = goals;
  if (!chosen.every(isString)) {
    return null;
  }
  return held({
    id,
    name,
    role,
    bookLanguages: codes,
    tier,
    goals: chosen,
    ...(theme === undefined ? {} : { theme }),
    ...(appLanguage === undefined ? {} : { appLanguage }),
    // It only feeds a note, so another value is left out and does not cost the account.
    ...(isDays(photosKeptDays) ? { photosKeptDays } : {}),
  });
}

function isDays(value: unknown): value is number {
  return typeof value === "number" && Number.isInteger(value) && value > 0;
}

/** The account as the device holds it: never with a birth date or what a parent gave. */
function held({ id, name, role, bookLanguages, tier, goals, theme, appLanguage, photosKeptDays }: Account): Account {
  return {
    id,
    name,
    role,
    bookLanguages,
    tier,
    goals,
    ...(theme === undefined ? {} : { theme }),
    ...(appLanguage === undefined ? {} : { appLanguage }),
    ...(photosKeptDays === undefined ? {} : { photosKeptDays }),
  };
}

/** A value of an account that one change sets. */
export type ChangedValue = "appLanguage" | "bookLanguages" | "goals" | "theme";

/** The account with this one value as the changed account has it, also where it has none. */
function withValue(account: Account, changed: Account, value: ChangedValue): Account {
  const others = Object.entries(account).filter(([key]) => key !== value);
  const taken = changed[value] === undefined ? [] : [[value, changed[value]] as const];
  return Object.fromEntries([...others, ...taken]) as unknown as Account;
}

export function createSignIn({ api, storage, scheduler }: SignInPorts): SignIn {
  function stored(): SignInState {
    return { kind: "unknown", lastAccount: readStored(storage, ACCOUNT_KEY, "account", accountOf) };
  }

  const state = signal(stored());
  const unanswered = signal(false);
  const retry = createBackoff(scheduler);
  // The requests about the sign-in leave one at a time, so each answer
  // describes the sign-in that the request before it left behind.
  let turn: Promise<unknown> = Promise.resolve();
  let underWay = 0;
  let waitingCheck: Promise<void> | null = null;
  let reloads = 0;
  // The confirmed changes of the signed-in account. A change leaves out of
  // turn, so a check can have read the account before it.
  let changes = 0;

  async function inTurn<Result>(ask: () => Promise<Result>, apply: (answer: Result) => void): Promise<Result> {
    const request = async (): Promise<Result> => {
      const reloadsBefore = reloads;
      const answer = await ask();
      underWay -= 1;
      // Another tab changed the sign-in after the request left: the check
      // that `reload` asked for decides, and this answer does not count.
      if (reloadsBefore === reloads) {
        apply(answer);
      }
      return answer;
    };
    underWay += 1;
    const result = underWay === 1 ? request() : turn.then(request);
    turn = result;
    return result;
  }

  function signedIn(answered: Account): void {
    const account = held(answered);
    retry.reset();
    unanswered.value = false;
    writeStored(storage, ACCOUNT_KEY, account);
    state.value = { kind: "signedIn", account };
  }

  function signedOut(): void {
    retry.reset();
    unanswered.value = false;
    removeStored(storage, ACCOUNT_KEY);
    state.value = { kind: "signedOut" };
  }

  async function check(): Promise<void> {
    // A check that has not left yet also answers whoever asks in the meantime.
    if (waitingCheck !== null) {
      return waitingCheck;
    }
    const waits = underWay > 0;
    let changesBefore = changes;
    const asked = inTurn(
      async () => {
        waitingCheck = null;
        changesBefore = changes;
        return api.getAccount();
      },
      (answer) => {
        if (answer.kind === "confirmed" && changesBefore !== changes) {
          // The answer may be older than a change, and would undo it.
          void check();
        } else if (answer.kind === "confirmed") {
          signedIn(answer.data);
        } else if (answer.kind === "notSignedIn") {
          signedOut();
        } else if (state.value.kind === "unknown") {
          unanswered.value = true;
          retry.later(() => void check());
        }
      },
    ).then(() => undefined);
    if (waits) {
      waitingCheck = asked;
    }
    return asked;
  }

  return {
    state,
    unanswered,
    check,
    signIn: async (credentials) =>
      inTurn(
        async () => {
          const before = state.value;
          if (before.kind === "signedIn") {
            // Until the answer arrives the browser may hold either sign-in, so no
            // account counts as signed in and nothing is sent in its name.
            state.value = { kind: "unknown", lastAccount: before.account };
          }
          return api.signIn(credentials);
        },
        (answer) => {
          if (answer.kind === "confirmed") {
            signedIn(answer.data);
          } else if (state.value.kind === "unknown") {
            // Refused or unanswered: the core server says whose sign-in the browser holds.
            void check();
          }
        },
      ),
    signOut: async () =>
      inTurn(
        async () => api.signOut(),
        (answer) => {
          if (answer.kind === "confirmed") {
            signedOut();
          }
        },
      ),
    accountChanged(account, changed) {
      const current = state.value;
      if (current.kind === "signedIn" && current.account.id === account.id) {
        changes += 1;
        signedIn(withValue(current.account, account, changed));
      }
    },
    expire() {
      signedOut();
      if (underWay > 0) {
        // The answer of a request that is under way may be older than this
        // one, so the core server is asked once more after it.
        void check();
      }
    },
    async reload() {
      reloads += 1;
      state.value = stored();
      return check();
    },
  };
}
