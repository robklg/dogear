// The onboarding: it takes a reader without a goal once through each setting.
// It lives in memory, moves no route and clears no form.
import { computed, effect, signal, untracked, type ReadonlySignal } from "@preact/signals";

import type { MessageKey } from "../messages";
import type { Account } from "./ports";
import { settingIds, type SettingId, type Settings } from "./settings";
import type { SignInState } from "./sign-in";

export interface Onboarding {
  /** Whether the onboarding stands in place of the chosen screen. */
  readonly isOpen: ReadonlySignal<boolean>;
  /** The setting of the step. */
  readonly setting: ReadonlySignal<SettingId>;
  /** The number of the step, from 1. */
  readonly number: ReadonlySignal<number>;
  readonly count: number;
  /** To the step before, or null on the first one. */
  readonly back: ReadonlySignal<(() => void) | null>;
  readonly isLast: ReadonlySignal<boolean>;
  /** Whether a change of the step waits for its answer, so the primary action waits too. */
  readonly waiting: ReadonlySignal<boolean>;
  /** Whether the last step has no saved goal yet, so the onboarding cannot end. */
  readonly unavailable: ReadonlySignal<boolean>;
  /** Whether a choice was not saved while the reader has no goal, so they can finish later. */
  readonly offersLater: ReadonlySignal<boolean>;
  /** `finishLater` while it is offered. */
  readonly later: ReadonlySignal<(() => void) | undefined>;
  /** The name by which the first step greets the reader. */
  readonly greeting: ReadonlySignal<string | undefined>;
  /** What the primary action of the step says. */
  readonly actionLabel: ReadonlySignal<MessageKey>;
  /** To the next step, and from the last one out of the onboarding. */
  readonly next: () => void;
  /** Leave the onboarding until the app is opened or signed in to again. */
  readonly finishLater: () => void;
}

export interface OnboardingPorts {
  readonly signIn: ReadonlySignal<SignInState>;
  readonly settings: Settings;
}

export function createOnboarding({ signIn, settings }: OnboardingPorts): Onboarding {
  /** The account whose onboarding is open, so that it stays once a goal is saved. */
  const openFor = signal<string | null>(null);
  const postponed = signal<string | null>(null);
  const step = signal(0);

  /** The account that the device shows, confirmed or being confirmed once more. */
  const account = computed<Account | null>(() => {
    const state = signIn.value;
    return state.kind === "signedIn" ? state.account : state.kind === "unknown" ? state.lastAccount : null;
  });
  // Only a confirmed sign-in opens it.
  const opens = computed(() => {
    const state = signIn.value;
    if (state.kind !== "signedIn") {
      return null;
    }
    const { id, role, goals } = state.account;
    return role === "reader" && goals.length === 0 && postponed.value !== id ? id : null;
  });
  const isOpen = computed(() => opens.value !== null || (openFor.value !== null && openFor.value === account.value?.id));

  function close(): void {
    openFor.value = null;
    step.value = 0;
  }

  effect(() => {
    const id = account.value?.id ?? null;
    const opening = opens.value;
    const confirmed = signIn.value.kind === "signedIn";
    untracked(() => {
      // A sign-out and another account end it, and "Finish later" holds no longer.
      if (openFor.peek() !== null && openFor.peek() !== id) {
        close();
      }
      if (confirmed ? postponed.peek() !== id : signIn.peek().kind === "signedOut") {
        postponed.value = null;
      }
      if (opening !== null && openFor.peek() !== opening) {
        step.value = 0;
        for (const setting of settingIds) {
          settings[setting].clearFailure();
        }
        openFor.value = opening;
      }
    });
  });

  const setting = computed<SettingId>(() => settingIds[step.value] ?? "goals");
  const isLast = computed(() => step.value === settingIds.length - 1);
  const hasGoal = computed(() => (account.value?.goals.length ?? 0) > 0);
  const waiting = computed(() => settings[setting.value].pending.value);
  const unavailable = computed(() => isLast.value && !hasGoal.value);
  const offersLater = computed(() => !hasGoal.value && settings[setting.value].failure.value !== null);
  const finishLater = (): void => {
    postponed.value = account.peek()?.id ?? null;
    close();
  };

  return {
    isOpen,
    setting,
    number: computed(() => step.value + 1),
    count: settingIds.length,
    back: computed(() =>
      step.value === 0
        ? null
        : () => {
            step.value -= 1;
          },
    ),
    isLast,
    waiting,
    unavailable,
    offersLater,
    later: computed(() => (offersLater.value ? finishLater : undefined)),
    greeting: computed(() => (step.value === 0 ? account.value?.name : undefined)),
    actionLabel: computed(() => (isLast.value ? "doneAction" : "onboardingNext")),
    next: () => {
      if (waiting.peek() || unavailable.peek()) {
        return;
      }
      if (isLast.peek()) {
        close();
      } else {
        step.value += 1;
      }
    },
    finishLater,
  };
}
