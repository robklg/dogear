import { computed, type ReadonlySignal } from "@preact/signals";

import type { MessageKey } from "../messages";
import type { DeviceReadingSession, PendingWrite } from "./device-record";
import type { ReadingSessionReads, RecordedReadingSession, Scheduler } from "./ports";
import { createRead, type ReadState } from "./read";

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
  /** The reading session as the core server last answered it, or null. */
  readonly recorded: ReadonlySignal<RecordedReadingSession | null>;
  /** Ask now for an assessment that waits for a retry: when the network returns. */
  readonly wake: () => Promise<void>;
  /** Ask again: the reading session on the core server gained a page. */
  readonly refresh: () => Promise<void>;
}

export interface AssessmentPorts {
  readonly reads: ReadingSessionReads;
  readonly scheduler: Scheduler;
  /** The submitted reading session on the device whose assessment to ask for, or null. */
  readonly readingSessionId: ReadonlySignal<string | null>;
  /** Whether that reading session was handed in with a summary, so a score follows. */
  readonly scoreFollows: ReadonlySignal<boolean>;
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
    session.kind === "submitted" &&
    !outbox.some((write) => write.kind !== "finish" && write.readingSessionId === session.id);
  return isAnswered ? session.id : null;
}

function assessmentOf(
  read: ReadState,
  readingSession: RecordedReadingSession | null,
  scoreFollows: boolean,
): AssessmentState {
  if (read.kind === "idle") {
    return NONE;
  }
  const isWithoutSummary = !scoreFollows || (read.kind === "loaded" && readingSession?.state !== "completed");
  if (read.kind === "refused" || isWithoutSummary) {
    return ABSENT;
  }
  // A score stays while the reading session is asked for again, also in vain.
  const score = readingSession?.assessment?.score;
  return score === undefined ? AWAITED : { kind: "arrived", score };
}

export function createAssessment(ports: AssessmentPorts): Assessment {
  const read = createRead({
    scheduler: ports.scheduler,
    key: ports.readingSessionId,
    maySend: ports.maySend,
    request: ports.reads.getReadingSession,
    onNotSignedIn: ports.onNotSignedIn,
    // The assessment worker answers some time after the summary, so a completed
    // reading session without an assessment is asked for again.
    isFinal: (readingSession) =>
      !ports.scoreFollows.peek() || readingSession.state !== "completed" || readingSession.assessment !== undefined,
  });
  const state = computed(() => assessmentOf(read.state.value, read.value.value, ports.scoreFollows.value));

  return {
    state,
    notice: computed(() => notices[state.value.kind]),
    score: computed(() => (state.value.kind === "arrived" ? String(state.value.score) : "")),
    recorded: read.value,
    wake: read.wake,
    refresh: read.refresh,
  };
}
