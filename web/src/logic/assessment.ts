import { computed, effect, signal, type ReadonlySignal } from "@preact/signals";

import type { MessageKey } from "../messages";
import { createBackoff } from "./backoff";
import type { DeviceReadingSession, PendingWrite } from "./device-record";
import type { ReadingSessionReads, Scheduler } from "./ports";

/** What the browser app knows of the assessment of the submitted reading session. */
export type AssessmentState =
  /** No reading session is submitted, or the core server has not answered its writes or confirmed the sign-in. */
  | { readonly kind: "none" }
  /** The assessment worker has not answered, or the core server is unreachable. */
  | { readonly kind: "awaited" }
  | { readonly kind: "arrived"; readonly score: number }
  /** The core server holds no summary of the reading session, so no assessment follows. */
  | { readonly kind: "absent" };

export interface Assessment {
  readonly state: ReadonlySignal<AssessmentState>;
  /** What to say about the assessment, or null. */
  readonly notice: ReadonlySignal<MessageKey | null>;
  /** The score for the placeholder of the notice. Empty until the assessment arrived. */
  readonly score: ReadonlySignal<string>;
  /** Ask now for an assessment that waits for a retry: when the network returns. */
  readonly wake: () => Promise<void>;
}

export interface AssessmentPorts {
  readonly reads: ReadingSessionReads;
  readonly scheduler: Scheduler;
  /** The submitted reading session on the device whose assessment to ask for, or null. */
  readonly readingSessionId: ReadonlySignal<string | null>;
  /** Whether the core server confirmed the sign-in of the account of the reading session. */
  readonly maySend: ReadonlySignal<boolean>;
  /** Called when the core server answers a request with "not signed in". */
  readonly onNotSignedIn: () => void;
}

const NONE: AssessmentState = { kind: "none" };
const AWAITED: AssessmentState = { kind: "awaited" };
const ABSENT: AssessmentState = { kind: "absent" };

const notices: Readonly<Record<AssessmentState["kind"], MessageKey | null>> = {
  none: null,
  awaited: "assessmentAwaited",
  arrived: "assessmentScore",
  absent: null,
};

/**
 * The submitted reading session to ask the assessment of, or null. The core
 * server has a summary to assess once it has answered every write of the
 * reading session.
 */
export function submissionToAssess(
  session: DeviceReadingSession,
  outbox: readonly PendingWrite[],
): string | null {
  const isAnswered =
    session.kind === "submitted" && !outbox.some((write) => write.readingSessionId === session.id);
  return isAnswered ? session.id : null;
}

export function createAssessment(ports: AssessmentPorts): Assessment {
  const { reads, readingSessionId, maySend } = ports;
  const state = signal<AssessmentState>(NONE);
  const retry = createBackoff(ports.scheduler);
  // The reading session that the state is about.
  let shownId: string | null = null;
  // The request whose answer counts. A change of the reading session or of
  // the sign-in makes an answer that is under way count for nothing: it may
  // say "not signed in" about a sign-in that has ended.
  let latest = 0;
  let asking: Promise<void> = Promise.resolve();

  function begin(id: string): void {
    asking = ask(id);
  }

  // The assessment worker answers some time after the summary, so the question
  // is repeated, further apart each time, until the assessment is there.
  async function ask(id: string): Promise<void> {
    latest += 1;
    const request = latest;
    const answer = await reads.getReadingSession(id);
    if (request !== latest) {
      return;
    }
    if (answer.kind === "notSignedIn") {
      ports.onNotSignedIn();
    } else if (answer.kind === "unreachable") {
      retry.later(() => {
        begin(id);
      });
    } else if (answer.kind === "rejected" || answer.data.state !== "completed") {
      state.value = ABSENT;
    } else if (answer.data.assessment === undefined) {
      retry.later(() => {
        begin(id);
      });
    } else {
      state.value = { kind: "arrived", score: answer.data.assessment.score };
    }
  }

  effect(() => {
    const id = readingSessionId.value;
    const maySendNow = maySend.value;
    retry.reset();
    latest += 1;
    if (id !== shownId) {
      shownId = id;
      state.value = NONE;
    }
    const known = state.peek().kind;
    if (id !== null && maySendNow && (known === "none" || known === "awaited")) {
      state.value = AWAITED;
      begin(id);
    }
  });

  return {
    state,
    notice: computed(() => notices[state.value.kind]),
    score: computed(() => (state.value.kind === "arrived" ? String(state.value.score) : "")),
    wake: () => {
      retry.now();
      return asking;
    },
  };
}
