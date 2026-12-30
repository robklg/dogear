// The reading sessions that the core server has not saved, as the books screen
// lists them, and what the reader can do about each.
import { computed, signal, type ReadonlySignal } from "@preact/signals";

import { locale, type MessageKey } from "../messages";
import type { Books } from "./books";
import { canChangeSummary, isEnded, writesOf, type HeldSession } from "./device-record";
import { MINUTE, readForOf, type ReadFor } from "./format";
import { rejectionMessage } from "./message-keys";
import type { Reading, WaitingCause } from "./reading";
import type { SignIn } from "./sign-in";
import { timerMilliseconds } from "./timer";

export interface UnsavedSession {
  readonly id: string;
  /** Empty while the app does not know the book. */
  readonly title: string;
  readonly cover: string | null;
  /** How long the reader read: a message and its values. Null where the device does not know it. */
  readonly readFor: ReadFor | null;
  /** What the reader wrote. Empty when there is nothing. */
  readonly summary: string;
  readonly reason: MessageKey;
  /** Whether the core server refused it for good. */
  readonly refused: boolean;
  /**
   * Whether the reader may discard it: it is refused for good, or the core server does not know its book, which may
   * never change. One that only waits because of an outage or a fault is not given up.
   */
  readonly canDiscard: boolean;
  /** Whether a change of the summary can repair the refusal. */
  readonly canChange: boolean;
  /** Whether sending it again can help: not where it was discarded or handed in on another device. */
  readonly canTryAgain: boolean;
}

export interface Unsaved {
  /** Those that wait after a failed attempt or were refused, in the order in which they started. */
  readonly sessions: ReadonlySignal<readonly UnsavedSession[]>;
  /** The reading session that the reader is asked about, whether to discard it, or null. */
  readonly asked: ReadonlySignal<string | null>;
  readonly tryAgain: (id: string) => void;
  /** Show the refused summary on the summary screen. */
  readonly change: (id: string) => void;
  readonly ask: (id: string) => void;
  readonly cancel: () => void;
  /** Discard the reading session that the reader was asked about. */
  readonly discard: () => void;
}

export interface UnsavedPorts {
  readonly signIn: Pick<SignIn, "unanswered">;
  readonly reading: Pick<Reading, "sessions" | "finished" | "waitingCauses" | "tryAgain" | "reopen" | "discard">;
  readonly books: Pick<Books, "titleOf" | "coverOf">;
  /** The reading sessions with a photo that waits, or null until the stored photos are read. */
  readonly waitingSessions: ReadonlySignal<ReadonlySet<string> | null>;
}

const waitingReason = {
  unreachable: "unsavedUnreachable",
  failed: "unsavedFailed",
} as const satisfies Readonly<Record<WaitingCause, MessageKey>>;

function reasonOf({ refusal }: HeldSession, cause: WaitingCause | undefined): MessageKey | null {
  if (refusal?.final === true) {
    return rejectionMessage[refusal.code];
  }
  return cause === undefined ? null : waitingReason[cause];
}

/** The minutes of the timer of one with a pause: its stop less its start counts the pauses too. */
function pausedMinutes({ startedAt, stoppedAt, pauses }: HeldSession): number | undefined {
  return startedAt === null || pauses === undefined
    ? undefined
    : Math.floor(timerMilliseconds({ startedAt, stoppedAt, pauses }) / MINUTE);
}

/** What the reader wrote. A skipped summary is an empty hand-in, and what was typed for it is the draft. */
function writtenOf({ summary, draft }: HeldSession): string {
  return summary === null || summary.text === "" ? draft : summary.text;
}

export function createUnsaved({ signIn, reading, books, waitingSessions }: UnsavedPorts): Unsaved {
  const asked = signal<string | null>(null);

  /** Why the last attempt failed. While the check of the sign-in gets no answer, none is made. */
  function causeOf(session: HeldSession): WaitingCause | undefined {
    const isHeldBack = signIn.unanswered.value && writesOf(session).length > 0;
    return isHeldBack ? "unreachable" : reading.waitingCauses.value.get(session.id);
  }

  /** The reading sessions that the device still holds of the reader. The rest it is about to forget. */
  const needed = computed(() => {
    const finished = reading.finished.value.filter((id) => waitingSessions.value?.has(id) !== true);
    return reading.sessions.value.filter(({ id }) => !finished.includes(id));
  });

  return {
    sessions: computed(() =>
      needed.value.flatMap((session) => {
        const reason = reasonOf(session, causeOf(session));
        return reason === null
          ? []
          : [
              {
                id: session.id,
                title: books.titleOf(session.bookId) ?? "",
                cover: books.coverOf(session.bookId),
                readFor:
                  session.startedAt === null || session.stoppedAt === null
                    ? null
                    : readForOf(session.startedAt, session.stoppedAt, locale.value, pausedMinutes(session)),
                summary: writtenOf(session),
                reason,
                refused: session.refusal?.final === true,
                canDiscard: session.refusal?.final === true || session.refusal?.code === "book_unknown",
                canChange: canChangeSummary(session),
                canTryAgain: session.refusal?.final === true && !canChangeSummary(session) && !isEnded(session),
              },
            ];
      }),
    ),
    asked,
    tryAgain: reading.tryAgain,
    change: reading.reopen,
    ask: (id) => {
      asked.value = id;
    },
    cancel: () => {
      asked.value = null;
    },
    discard: () => {
      const id = asked.peek();
      if (id !== null) {
        asked.value = null;
        reading.discard(id);
      }
    },
  };
}
