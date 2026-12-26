// The book progress of the book that a screen shows. The core server derives
// it, and the device keeps nothing of it.
import { computed, type ReadonlySignal } from "@preact/signals";

import { locale } from "../messages";
import type { BookProgressApi, Scheduler, Statistic } from "./ports";
import { createRead } from "./read";
import type { Reading } from "./reading";
import { bookStatistics, statisticsOf, valueIn, type ShownStatistic } from "./statistics";

export interface BookProgress {
  /** What the book screen shows. Empty while it is not known, and without a reading session. */
  readonly statistics: ReadonlySignal<readonly ShownStatistic[]>;
  /** The pages read in the book, or null while the core server has not told, or lacks what the device holds. */
  readonly pages: ReadonlySignal<number | null>;
  /** Ask now for what waits for a retry: when the network returns. */
  readonly wake: () => Promise<void>;
}

export interface BookProgressPorts {
  readonly api: BookProgressApi;
  readonly scheduler: Scheduler;
  readonly reading: Pick<Reading, "accountId" | "sessions" | "pendingWrites">;
  /** The book that a screen shows, or null. */
  readonly bookId: ReadonlySignal<string | null>;
  /** The reading sessions with a photo that waits, or null until the device knows. */
  readonly waitingSessions: ReadonlySignal<ReadonlySet<string> | null>;
  /** Whether the core server confirmed the sign-in of the account whose record the device shows. */
  readonly maySend: ReadonlySignal<boolean>;
  readonly onNotSignedIn: () => void;
}

const NOTHING: readonly Statistic[] = [];

export function createBookProgress(ports: BookProgressPorts): BookProgress {
  const { reading, bookId } = ports;

  /** Whether the reading session is handed in on the device, in the shown book. One that the device forgot may be. */
  function counts(readingSessionId: string): boolean {
    const session = reading.sessions.value.find(({ id }) => id === readingSessionId);
    return session === undefined || (session.bookId === bookId.value && session.summary !== null);
  }

  const isFinishPending = computed(() =>
    reading.pendingWrites.value.some((write) => write.kind === "finish" && write.bookId === bookId.value),
  );
  // The device holds something that changes the answer.
  const isBehind = computed(() => {
    const waiting = ports.waitingSessions.value;
    const isWritePending = reading.pendingWrites.value.some(
      (write) => write.kind !== "finish" && write.kind !== "discard" && counts(write.readingSessionId),
    );
    return isWritePending || waiting === null || [...waiting].some(counts);
  });

  const read = createRead<string, readonly Statistic[]>({
    scheduler: ports.scheduler,
    // Another account or another book starts again, and so does a book that the reader finished.
    key: computed(() => {
      const account = reading.accountId.value;
      const isKnown = account !== null && bookId.value !== null && !isFinishPending.value;
      return isKnown ? `${account} ${bookId.value}` : null;
    }),
    maySend: computed(() => ports.maySend.value && !isBehind.value),
    request: async (key) => ports.api.getBookProgress(key.split(" ")[1] ?? ""),
    onNotSignedIn: ports.onNotSignedIn,
  });

  const answer = computed(() => read.value.value ?? NOTHING);

  return {
    statistics: computed(() => {
      const sessions = valueIn(answer.value, "reading_sessions") ?? 0;
      return sessions === 0 ? [] : statisticsOf(answer.value, bookStatistics, locale.value);
    }),
    pages: computed(() => (isBehind.value ? null : valueIn(answer.value, "pages"))),
    wake: read.wake,
  };
}
