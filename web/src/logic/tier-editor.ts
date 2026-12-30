import { computed, signal, type ReadonlySignal } from "@preact/signals";

import type { MessageKey } from "../messages";
import { failureMessage } from "./message-keys";
import type { Account, AccountApi, TierSettings } from "./ports";
import { canAskSummary, canSkipSummary, isTier, tiers, type Tier } from "./tiers";

export const tierName: Readonly<Record<Tier, MessageKey>> = {
  starter: "tierStarter",
  explorer: "tierExplorer",
  navigator: "tierNavigator",
};

/** One choice of the tier of a reader: the tier by age, or a given one. */
export interface TierChoice {
  /** The given tier that the choice stands for. Empty for the tier by age. */
  readonly value: "" | Tier;
  /** The name of the tier that the reader gets. */
  readonly name: MessageKey;
  /** Whether this is the choice of the tier by age. */
  readonly byAge: boolean;
}

/** The birth date and the tier of one reader, as a parent sets them. */
export interface TierEditor {
  /** As YYYY-MM-DD, or empty while there is none. */
  readonly birthDate: ReadonlySignal<string>;
  /** The tier by age first, then each tier. */
  readonly choices: ReadonlySignal<readonly TierChoice[]>;
  /** The value of the choice that holds. */
  readonly chosen: ReadonlySignal<string>;
  /** What the tier of the reader means for a summary. */
  readonly hint: ReadonlySignal<"tierAsksNoSummary" | "tierAsksSkippableSummary" | "tierAsksSummary">;
  /** Whether a change waits for its answer. */
  readonly pending: ReadonlySignal<boolean>;
  /** Why the last change was not made, or null. The values show what the core server holds. */
  readonly failure: ReadonlySignal<MessageKey | null>;
  readonly clearFailure: () => void;
  /** An empty text clears the birth date. The given tier stays. */
  readonly setBirthDate: (birthDate: string) => Promise<void>;
  readonly choose: (value: string) => Promise<void>;
}

export interface TierEditorPorts {
  readonly api: Pick<AccountApi, "setTier">;
  readonly account: Account;
  /** Called when the core server answers a request with "not signed in". */
  readonly onNotSignedIn: () => void;
}

// A browser gives a date with a year such as 0002 while a person types the year.
const FIRST_TYPED_DATE = "1000";

export function createTierEditor({ api, account, onNotSignedIn }: TierEditorPorts): TierEditor {
  const held = signal(account);
  const pending = signal(false);
  const failure = signal<MessageKey | null>(null);
  const chosen = computed(() => held.value.givenTier ?? "");

  async function change(settings: TierSettings): Promise<void> {
    if (pending.peek()) {
      return;
    }
    failure.value = null;
    pending.value = true;
    const answer = await api.setTier(account.id, settings);
    pending.value = false;
    failure.value = failureMessage(answer);
    if (answer.kind === "confirmed") {
      held.value = answer.data;
    } else if (answer.kind === "notSignedIn") {
      onNotSignedIn();
    }
  }

  return {
    birthDate: computed(() => held.value.birthDate ?? ""),
    choices: computed(() => {
      const { tierByAge } = held.value;
      return [
        // Without a birth date the highest tier holds (TIER-001).
        { value: "" as const, name: tierName[tierByAge ?? "navigator"], byAge: true },
        ...tiers.map((tier) => ({ value: tier, name: tierName[tier], byAge: false })),
      ];
    }),
    chosen,
    hint: computed(() => {
      const { tier } = held.value;
      if (!canAskSummary(tier)) {
        return "tierAsksNoSummary";
      }
      return canSkipSummary(tier) ? "tierAsksSkippableSummary" : "tierAsksSummary";
    }),
    pending,
    failure,
    clearFailure: () => {
      failure.value = null;
    },
    setBirthDate: async (birthDate) => {
      const { birthDate: before = "", givenTier } = held.peek();
      if (birthDate === before || (birthDate !== "" && birthDate < FIRST_TYPED_DATE)) {
        return;
      }
      await change({
        ...(birthDate === "" ? {} : { birthDate }),
        ...(givenTier === undefined ? {} : { givenTier }),
      });
    },
    choose: async (value) => {
      const { birthDate } = held.peek();
      if (value !== chosen.peek()) {
        await change({
          ...(birthDate === undefined ? {} : { birthDate }),
          ...(isTier(value) ? { givenTier: value } : {}),
        });
      }
    },
  };
}
