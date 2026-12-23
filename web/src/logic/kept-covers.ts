// The covers of the books that the device keeps, so that the books screen
// shows them without the core server.
import { signal, type ReadonlySignal } from "@preact/signals";

import type { CoverApi, CoverStore } from "./ports";

export interface KeptCovers {
  /** The books whose cover the device holds. Empty until the store has answered. */
  readonly held: ReadonlySignal<ReadonlySet<string>>;
  /**
   * Keep the covers of these books and of no other. A cover never changes, so
   * one that is kept is not fetched again. One that gets no answer is fetched
   * at the next call.
   */
  readonly keep: (bookIds: readonly string[]) => Promise<void>;
}

export interface KeptCoversPorts {
  readonly api: CoverApi;
  readonly store: CoverStore;
}

export function createKeptCovers({ api, store }: KeptCoversPorts): KeptCovers {
  const held = signal<ReadonlySet<string>>(new Set());
  let wanted: readonly string[] = [];

  /** What the store holds now, or null without a store. */
  async function look(): Promise<ReadonlySet<string> | null> {
    const kept = await store.kept();
    held.value = new Set(kept);
    return kept === null ? null : held.peek();
  }

  async function fetchMissing(kept: ReadonlySet<string>): Promise<void> {
    const round = wanted;
    for (const id of round.filter((other) => !kept.has(other))) {
      const answer = await api.getBookCover(id);
      // A later call has a round of its own, which decides what is kept from here on.
      if (answer.kind === "unreachable" || answer.kind === "notSignedIn" || round !== wanted) {
        return;
      }
      if (answer.kind === "confirmed") {
        await store.put(id, answer.data);
      }
    }
  }

  async function follow(): Promise<void> {
    const kept = await look();
    if (kept === null) {
      return;
    }
    await Promise.all([...kept].filter((id) => !wanted.includes(id)).map(store.remove));
    await fetchMissing(kept);
    await look();
  }

  // One round at a time, so that a later call sees what an earlier one kept.
  let turn: Promise<unknown> = look();

  return {
    held,
    keep: async (bookIds) => {
      wanted = bookIds;
      const round = turn.then(follow);
      turn = round;
      return round;
    },
  };
}
