import { computed, signal, type ReadonlySignal } from "@preact/signals";

import type { MessageKey } from "../messages";
import { failureMessage } from "./message-keys";
import { isRecord } from "./shape";
import { languageCodeOf, type LanguageCode } from "./languages";
import type { Answer, BookApi, Candidate, CandidatePage, Covers, KeyValueStorage } from "./ports";
import { readStored, removeStored, writeStored } from "./stored";

/** Where the device keeps the language that a reader last chose to search in. */
export const SEARCH_LANGUAGE_KEY = "dogear.searchLanguage";

const MOST_CHIPS = 8;

/** An author that narrows the search. A chip is pressed while its author is the filter. */
export interface AuthorChip {
  readonly name: string;
  readonly pressed: boolean;
}

function languageOfStored(data: unknown): LanguageCode | null {
  return isRecord(data) && typeof data["language"] === "string" ? languageCodeOf(data["language"]) : null;
}

/** The authors of the candidates, the most frequent first and then in order of appearance. */
function authorsOf(candidates: readonly Candidate[]): readonly string[] {
  const counts = new Map<string, number>();
  for (const { authors } of candidates) {
    for (const name of new Set(authors)) {
      counts.set(name, (counts.get(name) ?? 0) + 1);
    }
  }
  // The sort is stable, so equal counts keep the order of appearance.
  return [...counts.entries()]
    .sort((one, other) => other[1] - one[1])
    .slice(0, MOST_CHIPS)
    .map(([name]) => name);
}

/** A candidate as a person chooses it. */
export interface CandidateChoice {
  readonly title: string;
  readonly author: string | null;
  /** The language of the edition, or null when the catalogue has none. */
  readonly language: LanguageCode | null;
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
  /** The language that the search is limited to, or null for any language. */
  readonly language: ReadonlySignal<LanguageCode | null>;
  /** The languages that the picker offers besides "any language". */
  readonly languageOptions: ReadonlySignal<readonly LanguageCode[]>;
  /** Keep the choice on the device, and search again when a search was made. */
  readonly chooseLanguage: (code: LanguageCode | null) => void;
  /** The authors that narrow the search: those of the candidates, or the one chosen. */
  readonly authorChips: ReadonlySignal<readonly AuthorChip[]>;
  /** Limit the search to the author, or lift the limit when it is the author chosen, and search again. */
  readonly chooseAuthor: (name: string) => void;
  /** Whether a next page of candidates exists. */
  readonly more: ReadonlySignal<boolean>;
  readonly loadingMore: ReadonlySignal<boolean>;
  /** Why the next page did not come, or null. The candidates stay. */
  readonly moreFailure: ReadonlySignal<MessageKey | null>;
  /** Ask the next page and add its candidates to the list. */
  readonly loadMore: () => Promise<void>;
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
  /** Keeps the language of the last choice. */
  readonly storage: KeyValueStorage;
  /** The languages that the account reads, or the language of the app while it has none. */
  readonly languages: ReadonlySignal<readonly LanguageCode[]>;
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
  storage,
  languages,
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
  const author = signal<string | null>(null);
  const more = signal(false);
  const loadingMore = signal(false);
  const moreFailure = signal<MessageKey | null>(null);
  // The choice of the device counts only while the picker offers it.
  const chosen = signal<LanguageCode | null>(readStored(storage, SEARCH_LANGUAGE_KEY, "searchLanguage", languageOfStored));
  const language = computed(() => {
    const kept = chosen.value;
    return kept !== null && languages.value.includes(kept) ? kept : null;
  });
  // What the last search asked, and the last page that it loaded. Null before a search.
  let asked: { readonly text: string; readonly language: LanguageCode | null; readonly author: string | null } | null =
    null;
  let page = 0;
  // Counts the searches and the resets. An answer to a search that a reset
  // overtook belongs to nobody any more.
  let generation = 0;

  function clearMessages(): void {
    failure.value = null;
    moreFailure.value = null;
  }

  function reset(): void {
    generation += 1;
    text.value = "";
    searching.value = false;
    found.value = [];
    author.value = null;
    more.value = false;
    loadingMore.value = false;
    asked = null;
    page = 0;
    clearMessages();
  }

  async function request(search: NonNullable<typeof asked>, wanted: number): Promise<Answer<CandidatePage>> {
    return api.searchBooks({
      text: search.text,
      ...(search.language === null ? {} : { language: search.language }),
      ...(search.author === null ? {} : { author: search.author }),
      page: wanted,
    });
  }

  /** "Not found" only when no candidate is left to show and no page is left to ask. */
  function nothingFound(): MessageKey | null {
    return found.peek().length === 0 && !more.peek() ? "bookNotFound" : null;
  }

  /** A search from page 1. The answer of an earlier search is ignored from now on. */
  async function search(withText: string, withAuthor: string | null): Promise<void> {
    clearMessages();
    found.value = [];
    more.value = false;
    loadingMore.value = false;
    author.value = withAuthor;
    if (accountId.peek() === null) {
      // Nothing is sent before the core server has confirmed the sign-in.
      failure.value = "tryAgainLater";
      return;
    }
    generation += 1;
    const mine = generation;
    const signIn = signIns();
    searching.value = true;
    const now = { text: withText, language: language.peek(), author: withAuthor };
    asked = now;
    page = 0;
    const answer = await request(now, 1);
    if (mine !== generation) {
      // The form is that of another account now, or was emptied, or a newer search began.
      return;
    }
    searching.value = false;
    failure.value = failureMessage(answer);
    if (answer.kind === "confirmed") {
      found.value = answer.data.candidates;
      more.value = answer.data.more;
      page = 1;
      failure.value = nothingFound();
    } else if (answer.kind === "notSignedIn" && signIn === signIns()) {
      onNotSignedIn();
    }
  }

  async function find(): Promise<void> {
    if (searching.value) {
      return;
    }
    await search(text.value, null);
  }

  async function loadMore(): Promise<void> {
    if (asked === null || !more.value || loadingMore.value || searching.value) {
      return;
    }
    const mine = generation;
    const signIn = signIns();
    const now = asked;
    moreFailure.value = null;
    loadingMore.value = true;
    const answer = await request(now, page + 1);
    if (mine !== generation) {
      return;
    }
    loadingMore.value = false;
    moreFailure.value = failureMessage(answer);
    if (answer.kind === "confirmed") {
      found.value = [...found.peek(), ...answer.data.candidates];
      more.value = answer.data.more;
      page += 1;
      failure.value = nothingFound();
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
      found.value.map((candidate) => ({
        title: candidate.title,
        author: candidate.author ?? null,
        language: candidate.language ?? null,
        coverUrl: candidate.coverId === undefined ? null : covers.ofCandidate(candidate.coverId),
        choice: candidate.author === undefined ? "chooseCandidateTitle" : "chooseCandidateTitleAuthor",
      })),
    ),
    failure,
    language,
    languageOptions: languages,
    chooseLanguage: (code) => {
      chosen.value = code;
      if (code === null) {
        removeStored(storage, SEARCH_LANGUAGE_KEY);
      } else {
        writeStored(storage, SEARCH_LANGUAGE_KEY, { language: code });
      }
      const wanted = text.peek().trim();
      if (asked !== null && wanted !== "") {
        void search(wanted, author.peek());
      }
    },
    authorChips: computed(() => {
      const named = author.value;
      return named === null
        ? authorsOf(found.value).map((name) => ({ name, pressed: false }))
        : [{ name: named, pressed: true }];
    }),
    chooseAuthor: (name) => {
      if (asked !== null) {
        void search(asked.text, author.peek() === name ? null : name);
      }
    },
    more,
    loadingMore,
    moreFailure,
    loadMore,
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
