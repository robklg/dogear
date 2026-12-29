import { computed, signal, type ReadonlySignal } from "@preact/signals";

import { isLocale, locale, messages, type MessageKey } from "../messages";
import { appLanguageChoices, createAppLanguageEditor, type AppLanguageEditor } from "./app-language";
import { createBookLanguagesEditor, type BookLanguagesEditor } from "./book-languages";
import type { ChosenReader } from "./chosen-reader";
import { languageName, type LanguageCode } from "./languages";
import { failureMessage } from "./message-keys";
import type { Account, AccountApi } from "./ports";
import { createTierEditor, type TierEditor } from "./tier-editor";

/** A reader of the household, with what a parent sets for them. */
export interface ReaderMember {
  readonly id: string;
  readonly name: string;
  readonly role: "reader";
  readonly editor: BookLanguagesEditor;
  readonly appLanguage: AppLanguageEditor;
  readonly tier: TierEditor;
  /** The app language in words: the language in its own name, or that of the device. */
  readonly appLanguageText: ReadonlySignal<string>;
  /** The names of the book languages, the first one first. */
  readonly bookLanguageNames: ReadonlySignal<readonly string[]>;
}

/** A parent of the household: their reading and their settings are theirs. */
export interface ParentMember {
  readonly id: string;
  readonly name: string;
  readonly role: "parent";
}

export type Member = ReaderMember | ParentMember;

// The functions are properties, so a component can pass one on as a handler.
export interface Household {
  /** The accounts of the household, ordered by name. Empty until the core server has listed them. */
  readonly members: ReadonlySignal<readonly Member[]>;
  /** What to say where the screens have no accounts to show, or null. */
  readonly notice: ReadonlySignal<MessageKey | null>;
  /** Ask the core server for the accounts: when the parent enters the screens of the household. */
  readonly load: () => Promise<void>;
  /**
   * Ask for the accounts again while there are none: when the network returns or the app comes to the foreground.
   * While a request is under way it sends none.
   */
  readonly wake: () => Promise<void>;
  /** The reader that the parent chose, or null while the list does not hold them. */
  readonly reader: ReadonlySignal<ReaderMember | null>;
  /** Keep the choice on the device and open the screen of that reader. */
  readonly choose: (readerId: string) => void;
  /** Whether the parent chose to change the languages of the reader. */
  readonly editing: ReadonlySignal<boolean>;
  /** What the button that starts and ends the editing says. */
  readonly editAction: ReadonlySignal<MessageKey>;
  readonly toggleEditing: () => void;
  /** End the editing and forget the failures: when the settings screen is left. */
  readonly leaveSettings: () => void;
}

export interface HouseholdPorts {
  readonly api: Pick<AccountApi, "listAccounts" | "setAppLanguage" | "setBookLanguages" | "setTier">;
  /** Whether the core server left the check of the sign-in unanswered. */
  readonly unanswered: ReadonlySignal<boolean>;
  /** The language of the app, which stands for an account without book languages. */
  readonly fallback: ReadonlySignal<LanguageCode>;
  readonly chosen: ChosenReader;
  /** Called when a reader is chosen: their screen opens next. */
  readonly onChosen: () => void;
  /** Called when the core server answers a request with "not signed in". */
  readonly onNotSignedIn: () => void;
}

export function createHousehold({
  api,
  unanswered,
  fallback,
  chosen,
  onChosen,
  onNotSignedIn,
}: HouseholdPorts): Household {
  const members = signal<readonly Member[]>([]);
  const notice = signal<MessageKey | null>("householdLoading");
  const editing = signal(false);
  // Counts the requests, so that an answer to an earlier one is not shown.
  let asked = 0;

  function readerOf(account: Account): ReaderMember {
    const held = signal(account.bookLanguages);
    const heldAppLanguage = signal(account.appLanguage ?? null);
    // The language of the app as this account sees it, where the app can tell.
    const appLanguageOfMember = computed(() => {
      const own = heldAppLanguage.value;
      return own !== null && isLocale(own) ? own : fallback.value;
    });
    const appLanguage = createAppLanguageEditor({
      api,
      accountId: () => account.id,
      held: heldAppLanguage,
      onConfirmed: (changed) => {
        heldAppLanguage.value = changed.appLanguage ?? null;
      },
      onNotSignedIn,
    });
    const editor = createBookLanguagesEditor({
      api,
      accountId: () => account.id,
      held,
      fallback: appLanguageOfMember,
      onConfirmed: (changed) => {
        held.value = changed.bookLanguages;
      },
      onNotSignedIn,
    });
    return {
      id: account.id,
      name: account.name,
      role: "reader",
      tier: createTierEditor({ api, account, onNotSignedIn }),
      appLanguage,
      editor,
      appLanguageText: computed(
        () =>
          appLanguageChoices.find(({ value }) => value === appLanguage.chosen.value)?.name ??
          messages.value.appLanguageDevice,
      ),
      bookLanguageNames: computed(() => editor.languages.value.map((code) => languageName(code, locale.value))),
    };
  }

  function memberOf(account: Account): Member {
    return account.role === "reader"
      ? readerOf(account)
      : { id: account.id, name: account.name, role: "parent" };
  }

  const reader = computed(() => {
    const readerId = chosen.held.value?.readerId;
    return (
      members.value.find((member): member is ReaderMember => member.role === "reader" && member.id === readerId) ?? null
    );
  });

  function leaveSettings(): void {
    editing.value = false;
    for (const member of members.peek()) {
      if (member.role === "reader") {
        member.editor.clearFailure();
        member.appLanguage.clearFailure();
        member.tier.clearFailure();
      }
    }
  }

  // The latest request while it has no answer.
  let underWay: Promise<void> | null = null;

  async function askFor(mine: number): Promise<void> {
    const answer = await api.listAccounts();
    if (mine !== asked) {
      return;
    }
    underWay = null;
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
  }

  async function load(): Promise<void> {
    asked += 1;
    notice.value = members.peek().length === 0 ? "householdLoading" : null;
    underWay = askFor(asked);
    return underWay;
  }

  return {
    members,
    // Without a confirmed sign-in nothing is asked for, so nothing is loading.
    notice: computed(() =>
      notice.value === "householdLoading" && unanswered.value ? "householdUnreachable" : notice.value,
    ),
    load,
    wake: async () => (members.peek().length > 0 ? undefined : (underWay ?? load())),
    reader,
    choose: (readerId) => {
      leaveSettings();
      chosen.choose(readerId);
      onChosen();
    },
    editing,
    editAction: computed(() => (editing.value ? "doneAction" : "readerSettingsEdit")),
    toggleEditing: () => {
      editing.value = !editing.value;
    },
    leaveSettings,
  };
}
