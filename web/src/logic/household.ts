import { computed, signal, type ReadonlySignal } from "@preact/signals";

import type { MessageKey } from "../messages";
import { createBookLanguagesEditor, type BookLanguagesEditor } from "./book-languages";
import type { LanguageCode } from "./languages";
import { failureMessage } from "./message-keys";
import type { Account, AccountApi } from "./ports";
import { createTierEditor, type TierEditor } from "./tier-editor";

/** An account of the household, with the editors of what a parent sets for it. */
export interface Member {
  readonly id: string;
  readonly name: string;
  readonly role: Account["role"];
  readonly editor: BookLanguagesEditor;
  /** Null for an account that takes no tier: that of a parent. */
  readonly tier: TierEditor | null;
}

export interface Household {
  /** The accounts of the household, ordered by name. Empty until the core server has listed them. */
  readonly members: ReadonlySignal<readonly Member[]>;
  /** What to say where the screen has no accounts to show, or null. */
  readonly notice: ReadonlySignal<MessageKey | null>;
  /** Ask the core server for the accounts. The screen asks each time it opens. */
  readonly load: () => Promise<void>;
}

export interface HouseholdPorts {
  readonly api: Pick<AccountApi, "listAccounts" | "setBookLanguages" | "setTier">;
  /** Whether the core server left the check of the sign-in unanswered. */
  readonly unanswered: ReadonlySignal<boolean>;
  /** The language of the app, which stands for an account without book languages. */
  readonly fallback: LanguageCode;
  /** Called with an account as the core server holds it after a change. */
  readonly onConfirmed: (account: Account) => void;
  /** Called when the core server answers a request with "not signed in". */
  readonly onNotSignedIn: () => void;
}

export function createHousehold({ api, unanswered, fallback, onConfirmed, onNotSignedIn }: HouseholdPorts): Household {
  const members = signal<readonly Member[]>([]);
  const notice = signal<MessageKey | null>("householdLoading");
  // Counts the requests, so that an answer to an earlier one is not shown.
  let asked = 0;

  function memberOf(account: Account): Member {
    const held = signal(account.bookLanguages);
    return {
      id: account.id,
      name: account.name,
      role: account.role,
      tier: account.role === "reader" ? createTierEditor({ api, account, onNotSignedIn }) : null,
      editor: createBookLanguagesEditor({
        api,
        accountId: () => account.id,
        held,
        fallback,
        onConfirmed: (changed) => {
          held.value = changed.bookLanguages;
          onConfirmed(changed);
        },
        onNotSignedIn,
      }),
    };
  }

  return {
    members,
    // Without a confirmed sign-in nothing is asked for, so nothing is loading.
    notice: computed(() =>
      notice.value === "householdLoading" && unanswered.value ? "householdUnreachable" : notice.value,
    ),
    load: async () => {
      asked += 1;
      const mine = asked;
      notice.value = members.peek().length === 0 ? "householdLoading" : null;
      const answer = await api.listAccounts();
      if (mine !== asked) {
        return;
      }
      if (answer.kind === "confirmed") {
        members.value = answer.data.map(memberOf);
        notice.value = null;
      } else {
        members.value = [];
        notice.value = answer.kind === "unreachable" || answer.kind === "failed" ? "householdUnreachable" : failureMessage(answer);
        if (answer.kind === "notSignedIn") {
          onNotSignedIn();
        }
      }
    },
  };
}
