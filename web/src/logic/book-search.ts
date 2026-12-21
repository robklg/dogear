import { computed, signal, type ReadonlySignal } from "@preact/signals";

import type { MessageKey } from "../messages";
import { failureMessage } from "./message-keys";
import type { BookApi, Candidate, Covers } from "./ports";

/** A candidate as a person chooses it. */
export interface CandidateChoice {
  readonly title: string;
  readonly author: string | null;
  /** Where the browser finds the cover, or null when the catalogue has none. */
  readonly coverUrl: string | null;
  /** The name of the button that chooses it: with the author, when the catalogue knows one, so that editions differ. */
  readonly choice: MessageKey;
}

// The functions are properties, so a component can pass one on as a handler.
export interface BookSearch {
  /** What the person typed to find a book. */
  readonly text: ReadonlySignal<string>;
  readonly searching: ReadonlySignal<boolean>;
  /** What the button of the search says: what it does, or that a search is under way. */
  readonly action: ReadonlySignal<MessageKey>;
  /** The candidates of the last search, the best match first. They stay after a choice, so that a reader who goes back can choose another. */
  readonly candidates: ReadonlySignal<readonly CandidateChoice[]>;
  /** Why the last search gave no candidate to choose from, or null. */
  readonly failure: ReadonlySignal<MessageKey | null>;
  readonly changeText: (text: string) => void;
  /**
   * Ask the catalogue through the core server. The request is sent once: a
   * person who gets no answer presses the button again.
   */
  readonly find: () => Promise<void>;
  /** Give the nth candidate to the form. */
  readonly choose: (index: number) => void;
  /** Forget what the last search said. */
  readonly clearMessages: () => void;
  /**
   * Remember the search of now. The function that it gives forgets the text,
   * the candidates and the messages, unless the person used the search since.
   */
  readonly resetIfUnused: () => () => void;
}

export interface BookSearchPorts {
  readonly api: Pick<BookApi, "searchBooks">;
  readonly covers: Covers;
  /** The account whose sign-in the core server confirmed, or null. */
  readonly accountId: ReadonlySignal<string | null>;
  /** The account that the form and the list belong to. A search belongs to it too. */
  readonly owner: ReadonlySignal<string | null>;
  /** How often the sign-in changed. An answer "not signed in" to a request of an earlier sign-in says nothing about the sign-in of now. */
  readonly signIns: () => number;
  /** Fill the form to add a book with a candidate. */
  readonly fill: (candidate: Candidate) => void;
  readonly onNotSignedIn: () => void;
}

export function createBookSearch({
  api,
  covers,
  accountId,
  owner,
  signIns,
  fill,
  onNotSignedIn,
}: BookSearchPorts): BookSearch {
  const text = signal("");
  const searching = signal(false);
  const found = signal<readonly Candidate[]>([]);
  const failure = signal<MessageKey | null>(null);
  // Counts the searches and the resets. An answer to a search that a reset
  // overtook belongs to nobody any more.
  let generation = 0;

  function clearMessages(): void {
    failure.value = null;
  }

  function reset(): void {
    generation += 1;
    text.value = "";
    searching.value = false;
    found.value = [];
    clearMessages();
  }

  async function find(): Promise<void> {
    if (searching.value) {
      return;
    }
    clearMessages();
    found.value = [];
    if (accountId.peek() === null) {
      // Nothing is sent before the core server has confirmed the sign-in.
      failure.value = "tryAgainLater";
      return;
    }
    generation += 1;
    const mine = generation;
    const signIn = signIns();
    searching.value = true;
    const answer = await api.searchBooks(text.value);
    if (mine !== generation) {
      // The form is that of another account now, or was emptied.
      return;
    }
    searching.value = false;
    failure.value = failureMessage(answer);
    if (answer.kind === "confirmed") {
      found.value = answer.data;
      failure.value = answer.data.length === 0 ? "bookNotFound" : null;
    } else if (answer.kind === "notSignedIn" && signIn === signIns()) {
      onNotSignedIn();
    }
  }

  owner.subscribe(reset);

  return {
    text,
    searching,
    action: computed(() => (searching.value ? "findBookWaiting" : "findBookAction")),
    candidates: computed(() =>
      found.value.map(({ title, author, coverId }) => ({
        title,
        author: author ?? null,
        coverUrl: coverId === undefined ? null : covers.ofCandidate(coverId),
        choice: author === undefined ? "chooseCandidateTitle" : "chooseCandidateTitleAuthor",
      })),
    ),
    failure,
    changeText: (value) => {
      text.value = value;
    },
    find,
    choose: (index) => {
      const candidate = found.peek()[index];
      if (candidate !== undefined) {
        clearMessages();
        fill(candidate);
      }
    },
    clearMessages,
    resetIfUnused: () => {
      const before = { text: text.peek(), found: found.peek() };
      return () => {
        if (!searching.peek() && text.peek() === before.text && found.peek() === before.found) {
          reset();
        }
      };
    },
  };
}
