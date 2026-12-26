import { computed, signal, type ReadonlySignal } from "@preact/signals";

import type { MessageKey } from "../messages";
import { createAccountChange, type AccountChangePorts } from "./account-change";
import type { AccountApi } from "./ports";
import { skillsOf, type Skill } from "./skills";

/** The goals of the signed-in account. */
export interface GoalsEditor {
  /** The goals that the reader wants while a change waits for its answer, else those of the core server. */
  readonly chosen: ReadonlySignal<readonly Skill[]>;
  /** Whether a change waits for its answer. */
  readonly pending: ReadonlySignal<boolean>;
  /** Why the last change was not made, or null. The goals show what the core server holds. */
  readonly failure: ReadonlySignal<MessageKey | null>;
  readonly clearFailure: () => void;
  /** Choose the skill, or take it away. A tap during a request is sent after its answer. */
  readonly toggle: (skill: Skill) => Promise<void>;
}

export interface GoalsEditorPorts extends AccountChangePorts {
  readonly api: Pick<AccountApi, "setGoals">;
  /** The goals that the core server holds for the account. A skill can be unknown to the app. */
  readonly held: ReadonlySignal<readonly string[]>;
}

export function createGoalsEditor({ api, held, ...ports }: GoalsEditorPorts): GoalsEditor {
  const change = createAccountChange(ports);
  // The latest choice of the account that taps, until it is answered.
  const wanted = signal<{ readonly accountId: string | null; readonly goals: readonly Skill[] } | null>(null);
  const chosen = computed(() => {
    const known = skillsOf(held.value);
    const latest = wanted.value;
    return latest?.accountId === ports.accountId() ? latest.goals : known;
  });

  /** Send the latest choice, and each later one, until the core server holds it or refuses. */
  async function send(): Promise<void> {
    for (let next = wanted.peek(); next !== null; next = wanted.peek()) {
      const sent = next.goals;
      const answer = await change.send(async () => api.setGoals(sent));
      if (answer?.kind !== "confirmed" || wanted.peek()?.goals === sent) {
        wanted.value = null;
      }
    }
  }

  return {
    chosen,
    pending: change.pending,
    failure: change.failure,
    clearFailure: change.clearFailure,
    toggle: async (skill) => {
      const accountId = ports.accountId();
      const isPending = change.pending.peek();
      // A request of another account is under way: its answer comes first.
      if (isPending && wanted.peek()?.accountId !== accountId) {
        return;
      }
      const current = chosen.peek();
      const next = current.includes(skill) ? current.filter((other) => other !== skill) : [...current, skill];
      wanted.value = { accountId, goals: skillsOf(next) };
      if (!isPending) {
        await send();
      }
    },
  };
}
