import { computed, signal, type ReadonlySignal } from "@preact/signals";

import type { MessageKey } from "../messages";
import { failureMessage, rejectionMessage } from "./message-keys";
import { isRecord } from "./shape";
import { languageCodeOf, type LanguageCode } from "./languages";
import type { Answer, BookApi, Candidate, CandidatePage, Covers, KeyValueStorage, PhotoScaler, Recognition } from "./ports";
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
  /** Who translated the edition, or null when the catalogue names none. */
  readonly translator: string | null;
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
  /** Whether a photo or a text is being read by an LLM. */
  readonly recognising: ReadonlySignal<boolean>;
  /** Why a photo was not read, or null. The text of the field stays. */
  readonly recognitionFailure: ReadonlySignal<MessageKey | null>;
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
  /**
   * Scale the photo of a cover, have it read, and search with what it shows:
   * the ISBN, or else the title with the author. The photo is sent once.
   */
  readonly searchPhoto: (image: Blob) => Promise<void>;
  /** What a photo or a split text showed when no candidate matched it, or null. */
  readonly unfound: ReadonlySignal<Recognition | null>;
  /** Open the form to type the book, filled with `unfound`. */
  readonly typeUnfound: () => void;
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
  readonly api: Pick<BookApi, "searchBooks" | "recognisePhoto" | "recogniseText">;
  readonly covers: Covers;
  readonly photos: PhotoScaler;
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
  /** Fill the form to type a book with what an LLM read of it. */
  readonly fillRecognition: (recognition: Recognition) => void;
  readonly onNotSignedIn: () => void;
}

export function createBookSearch({
  api,
  covers,
  photos,
  storage,
  languages,
  accountId,
  owner,
  signIns,
  fill,
  fillRecognition,
  onNotSignedIn,
}: BookSearchPorts): BookSearch {
  const text = signal("");
  const searching = signal(false);
  const recognising = signal(false);
  const recognitionFailure = signal<MessageKey | null>(null);
  const found = signal<readonly Candidate[]>([]);
  const unfound = signal<Recognition | null>(null);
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
    recognitionFailure.value = null;
    moreFailure.value = null;
  }

  function reset(): void {
    generation += 1;
    text.value = "";
    searching.value = false;
    recognising.value = false;
    found.value = [];
    unfound.value = null;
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

  /**
   * A search from page 1. The answer of an earlier search is ignored from now
   * on. It tells whether this search is the latest and its first page is all
   * there is, and holds no candidate.
   */
  async function search(
    withText: string,
    withAuthor: string | null,
    withLanguage: LanguageCode | null = language.peek(),
  ): Promise<"empty" | "other"> {
    clearMessages();
    recognising.value = false;
    found.value = [];
    unfound.value = null;
    more.value = false;
    loadingMore.value = false;
    author.value = withAuthor;
    if (accountId.peek() === null) {
      // Nothing is sent before the core server has confirmed the sign-in.
      failure.value = "tryAgainLater";
      return "other";
    }
    generation += 1;
    const mine = generation;
    const signIn = signIns();
    searching.value = true;
    const now = { text: withText, language: withLanguage, author: withAuthor };
    asked = now;
    page = 0;
    const answer = await request(now, 1);
    if (mine !== generation) {
      // The form is that of another account now, or was emptied, or a newer search began.
      return "other";
    }
    searching.value = false;
    failure.value = failureMessage(answer);
    if (answer.kind === "confirmed") {
      found.value = answer.data.candidates;
      more.value = answer.data.more;
      page = 1;
      failure.value = nothingFound();
      return failure.peek() === null ? "other" : "empty";
    }
    if (answer.kind === "notSignedIn" && signIn === signIns()) {
      onNotSignedIn();
    }
    return "other";
  }

  /** What a recognition searches: the ISBN alone, or else the title with the author. Null when it names neither. */
  function queryOf({ title, author: named, isbn }: Recognition): { readonly text: string; readonly author: string | null } | null {
    if (isbn !== undefined) {
      return { text: isbn, author: null };
    }
    return title === undefined ? null : { text: title, author: named ?? null };
  }

  /** Search with what an LLM read, and show the field as it was searched. Keeps the recognition when nothing matches it. */
  async function searchRecognition(recognition: Recognition): Promise<"empty" | "other"> {
    const outcome = await searchWith(recognition);
    if (outcome === "empty") {
      unfound.value = recognition;
    }
    return outcome;
  }

  async function searchWith(recognition: Recognition): Promise<"empty" | "other"> {
    const query = queryOf(recognition);
    if (query === null) {
      recognitionFailure.value = rejectionMessage.book_not_recognised;
      return "other";
    }
    text.value = query.text;
    const { isbn, title, author: named } = recognition;
    if (isbn === undefined) {
      return search(query.text, query.author);
    }
    // An ISBN names one edition, so no language narrows it.
    const first = await search(query.text, null, null);
    if (first !== "empty" || title === undefined || (title === query.text && named === undefined)) {
      return first;
    }
    // The catalogue does not know the ISBN: the title with the author is the next best.
    text.value = title;
    return search(title, named ?? null);
  }

  /** The answer of the core server to a recognition, as the recognition, or null after the message of the failure. */
  function recognitionOf(answer: Answer<Recognition>, signIn: number): Recognition | null {
    if (answer.kind === "confirmed") {
      return answer.data;
    }
    if (answer.kind === "notSignedIn" && signIn === signIns()) {
      onNotSignedIn();
    }
    return null;
  }

  async function searchPhoto(image: Blob): Promise<void> {
    clearMessages();
    if (accountId.peek() === null) {
      // Nothing is sent before the core server has confirmed the sign-in.
      recognitionFailure.value = "tryAgainLater";
      return;
    }
    // A newer search or photo overtakes this one from now on.
    generation += 1;
    const mine = generation;
    const signIn = signIns();
    // A search or a next page in flight is overtaken: nobody resets its flag after this.
    searching.value = false;
    loadingMore.value = false;
    recognising.value = true;
    const photo = await photos.scale(image);
    if (mine !== generation) {
      return;
    }
    if (photo === null) {
      recognising.value = false;
      recognitionFailure.value = rejectionMessage.book_photo_malformed;
      return;
    }
    const answer = await api.recognisePhoto(photo);
    if (mine !== generation) {
      return;
    }
    recognising.value = false;
    const read = recognitionOf(answer, signIn);
    if (read === null) {
      recognitionFailure.value = failureMessage(answer);
      return;
    }
    const { language: spoken } = read;
    if (spoken !== undefined && languages.peek().includes(spoken)) {
      // The language of the photo is no choice of the reader, so the device keeps nothing.
      chosen.value = spoken;
    }
    await searchRecognition(read);
  }

  /**
   * The search found nothing: ask an LLM which part of the text is the title
   * and which the author, and search once more with them. A failure leaves the
   * plain message of the search.
   */
  async function split(typed: string): Promise<void> {
    const mine = generation;
    const signIn = signIns();
    const notFound = failure.peek();
    failure.value = null;
    recognising.value = true;
    const answer = await api.recogniseText(typed);
    if (mine !== generation) {
      return;
    }
    recognising.value = false;
    const read = recognitionOf(answer, signIn);
    const query = read === null ? null : queryOf(read);
    if (query === null || (query.author === null && query.text.trim().toLowerCase() === typed.trim().toLowerCase())) {
      failure.value = notFound;
      return;
    }
    // The language of a text is no word of the reader's about the book, so the picker stays.
    await searchRecognition(read ?? {});
  }

  async function find(): Promise<void> {
    if (searching.value) {
      return;
    }
    const typed = text.value;
    if ((await search(typed, null)) === "empty") {
      await split(typed);
    }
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
    recognising,
    recognitionFailure,
    action: computed(() => (searching.value ? "findBookWaiting" : "findBookAction")),
    candidates: computed(() =>
      found.value.map((candidate) => ({
        title: candidate.title,
        author: candidate.author ?? null,
        translator: candidate.translator ?? null,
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
    searchPhoto,
    unfound,
    typeUnfound: () => {
      const read = unfound.peek();
      if (read !== null) {
        clearMessages();
        fillRecognition(read);
      }
    },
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
