import { computed, signal, type ReadonlySignal } from "@preact/signals";

import type { MessageKey } from "../messages";
import { failureMessage, rejectionMessage } from "./message-keys";
import { isRecord } from "./shape";
import { languageCodeOf, type LanguageCode } from "./languages";
import { storedSearchOf, type Asked } from "./stored-search";
import type {
  Answer,
  BookApi,
  Candidate,
  CandidatePage,
  Clock,
  Covers,
  KeyValueStorage,
  PhotoScaler,
  Recognition,
} from "./ports";
import { readStored, removeStored, writeStored } from "./stored";

/** Where the device keeps the language that a reader last chose to search in. */
export const SEARCH_LANGUAGE_KEY = "dogear.searchLanguage";

/** Where the device keeps the last search, with the account that made it. */
export const SEARCH_KEY = "dogear.search";

/** How long a kept search is shown again. */
const KEEP_MILLISECONDS = 24 * 60 * 60 * 1000;

const MOST_CHIPS = 8;

function editionOf({ publisher, year }: Candidate): string | null {
  const known = [publisher, year === undefined ? undefined : String(year)].filter((part) => part !== undefined);
  return known.length === 0 ? null : known.join(" · ");
}

/** Whether two candidates are one edition for a person: the same title, author and cover. */
function sameEdition(one: Candidate, other: Candidate): boolean {
  return one.title === other.title && one.author === other.author && one.coverId === other.coverId;
}

/** What a search did: found nothing, or was overtaken ("stale") and so changed nothing, or else. */
type Outcome = "empty" | "other" | "stale";

/** The searches of one request of a person: the ISBN first, then the texts in order of preference. */
interface Plan {
  readonly isbn: string | null;
  readonly texts: readonly Asked[];
  /** Whether the field shows the text that found the candidates. */
  readonly showUsed: boolean;
  /** Whether the texts follow the language of the picker. An ISBN alone names one edition, so no language narrows it. */
  readonly followsLanguage: boolean;
}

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
  /** Who published the edition, or null when the catalogue names none. */
  readonly publisher: string | null;
  /** The year of the edition, or null when the catalogue names none. */
  readonly year: number | null;
  /** The publisher and the year as a person reads them, "Publisher · 2012", or null when the catalogue names neither. */
  readonly edition: string | null;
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
  /** Keeps the language of the last choice, and the last search. */
  readonly storage: KeyValueStorage;
  /** Dates the kept search. */
  readonly clock: Clock;
  /** The languages that the account reads, or the language of the app while it has none. */
  readonly languages: ReadonlySignal<readonly LanguageCode[]>;
  /** The account whose sign-in the core server confirmed, or null. */
  readonly accountId: ReadonlySignal<string | null>;
  /** Whether the core server confirmed that nobody is signed in. */
  readonly signedOut: ReadonlySignal<boolean>;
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
  clock,
  languages,
  accountId,
  signedOut,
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
  let asked: Asked | null = null;
  let page = 0;
  // Counts the searches and the resets. An answer to a search that a reset
  // overtook belongs to nobody any more.
  let generation = 0;

  function clearMessages(): void {
    failure.value = null;
    recognitionFailure.value = null;
    moreFailure.value = null;
  }

  // The candidates of the ISBN that the last search put before those of its text.
  let ahead: readonly Candidate[] = [];
  // The ISBN that gave them, while the field still shows it.
  let aheadIsbn: string | null = null;
  // The plan of the last recognition, with the text that the field showed after it. A new choice of language repeats it.
  let repeatable: { readonly plan: Plan; readonly field: string } | null = null;

  /** Take the kept search off the device, with the copy that reading an unreadable one leaves. */
  function forget(): void {
    removeStored(storage, SEARCH_KEY);
    removeStored(storage, `${SEARCH_KEY}.unreadable`);
  }

  function persist(): void {
    const account = owner.peek();
    if (account === null || asked === null) {
      return;
    }
    const kept = {
      owner: account,
      savedAt: clock.now(),
      text: text.peek(),
      asked,
      candidates: found.peek(),
      ahead,
      isbn: aheadIsbn,
      page,
      more: more.peek(),
      unfound: unfound.peek(),
    };
    writeStored(storage, SEARCH_KEY, kept);
  }

  /** Show the search that the device kept, when it is that of the account and not older than a day. No request is sent. */
  function restore(account: string | null): void {
    if (account === null) {
      return;
    }
    const kept = readStored(storage, SEARCH_KEY, "bookSearch", storedSearchOf);
    const age = clock.now() - (kept?.savedAt ?? 0);
    if (kept?.owner !== account || age < 0 || age >= KEEP_MILLISECONDS) {
      forget();
      return;
    }
    if (kept.asked.language !== null) {
      // Shown, not kept: the device holds only what the reader chose.
      chosen.value = kept.asked.language;
    }
    ahead = kept.ahead;
    aheadIsbn = kept.isbn;
    text.value = kept.text;
    found.value = kept.candidates;
    unfound.value = kept.unfound;
    author.value = kept.asked.author;
    more.value = kept.more;
    asked = kept.asked;
    page = kept.page;
  }

  function reset(): void {
    clearState();
    forget();
  }

  function clearState(): void {
    ahead = [];
    aheadIsbn = null;
    repeatable = null;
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
  ): Promise<Outcome> {
    repeatable = null;
    return run({ isbn: null, texts: [{ text: withText, language: withLanguage, author: withAuthor }], showUsed: false, followsLanguage: true });
  }

  /** Whether a page confirmed that the catalogue has nothing for the text. */
  function isEmpty(answer: Answer<CandidatePage>): boolean {
    return answer.kind === "confirmed" && answer.data.candidates.length === 0 && !answer.data.more;
  }

  /**
   * A search from page 1 of the candidates of the ISBN, if the plan has one,
   * and then of the first text that finds a candidate, or the last text.
   * The answer of an earlier search is ignored from now on.
   */
  async function run(plan: Plan): Promise<Outcome> {
    const [firstText] = plan.texts;
    clearMessages();
    recognising.value = false;
    ahead = [];
    aheadIsbn = null;
    found.value = [];
    unfound.value = null;
    more.value = false;
    loadingMore.value = false;
    author.value = firstText?.author ?? null;
    if (accountId.peek() === null || firstText === undefined) {
      // Nothing is sent before the core server has confirmed the sign-in.
      failure.value = "tryAgainLater";
      return "other";
    }
    generation += 1;
    const mine = generation;
    const signIn = signIns();
    searching.value = true;
    asked = firstText;
    page = 0;
    // An ISBN names one edition, so no language narrows it. Its answer, whatever it is, is no reason to skip the text.
    const isbnAnswer = plan.isbn === null ? null : await request({ text: plan.isbn, language: null, author: null }, 1);
    if (mine !== generation) {
      return "stale";
    }
    const first = isbnAnswer?.kind === "confirmed" ? isbnAnswer.data.candidates : [];
    let used = firstText;
    let answer = await request(firstText, 1);
    for (const next of plan.texts.slice(1)) {
      if (mine !== generation || !isEmpty(answer)) {
        break;
      }
      // Nothing has the translator in it: the title with the author is the next best.
      used = next;
      asked = next;
      author.value = next.author;
      answer = await request(next, 1);
    }
    if (mine !== generation) {
      // The form is that of another account now, or was emptied, or a newer search began.
      return "stale";
    }
    searching.value = false;
    failure.value = failureMessage(answer);
    ahead = first;
    aheadIsbn = first.length === 0 ? null : plan.isbn;
    found.value = first;
    if (answer.kind === "confirmed") {
      found.value = [...first, ...answer.data.candidates.filter((one) => !first.some((other) => sameEdition(one, other)))];
      more.value = answer.data.more;
      page = 1;
      failure.value = nothingFound();
      if (plan.showUsed && first.length === 0) {
        // The field shows what was searched, unless the ISBN found its book.
        text.value = used.text;
      }
      persist();
      return failure.peek() === null ? "other" : "empty";
    }
    if (answer.kind === "notSignedIn" && signIn === signIns()) {
      onNotSignedIn();
    }
    return "other";
  }

  /** What a recognition shows in the field: the ISBN, or else the title followed by the translator. Null when it names neither. */
  function queryOf({ title, author: named, translator, isbn }: Recognition): { readonly text: string; readonly author: string | null } | null {
    if (isbn !== undefined) {
      return { text: isbn, author: null };
    }
    return title === undefined
      ? null
      : { text: translator === undefined ? title : `${title} ${translator}`, author: named ?? null };
  }

  /** Search with what an LLM read, and show the field as it was searched. Keeps the recognition when nothing matches it. */
  async function searchRecognition(recognition: Recognition): Promise<Outcome> {
    const outcome = await searchWith(recognition);
    if (outcome === "empty") {
      unfound.value = recognition;
      persist();
    }
    return outcome;
  }

  /** The searches of a recognition: the ISBN, the title with the translator, then the title alone. */
  function planOf({ isbn, title, translator, author: named }: Recognition): Plan {
    const sought = (text: string): Asked => ({ text, language: language.peek(), author: named ?? null });
    if (title === undefined || (isbn !== undefined && title === isbn && named === undefined && translator === undefined)) {
      // The ISBN alone. An ISBN names one edition, so no language narrows it.
      return { isbn: null, texts: [{ text: isbn ?? "", language: null, author: null }], showUsed: true, followsLanguage: false };
    }
    const first = translator === undefined ? title : `${title} ${translator}`;
    const withAuthor = translator === undefined ? [sought(title)] : [sought(first), sought(title)];
    // The author filters every search, and goes only when none of them found a book.
    const without = named === undefined ? [] : [{ text: first, language: language.peek(), author: null }];
    return { isbn: isbn ?? null, texts: [...withAuthor, ...without], showUsed: true, followsLanguage: true };
  }

  async function searchWith(recognition: Recognition): Promise<Outcome> {
    const query = queryOf(recognition);
    if (query === null) {
      recognitionFailure.value = rejectionMessage.book_not_recognised;
      return "other";
    }
    text.value = query.text;
    return runRecognised(planOf(recognition));
  }

  /** The plan of the last recognition in the language that is chosen now, while the field still shows what it showed after it. */
  function repeatedPlan(field: string): Plan | null {
    const again = repeatable;
    if (again?.field !== field) {
      return null;
    }
    const kept = again.plan.followsLanguage ? language.peek() : null;
    return { ...again.plan, texts: again.plan.texts.map((one) => ({ ...one, language: kept })) };
  }

  /** Run the plan of a recognition, and keep it for a new choice of language. */
  async function runRecognised(plan: Plan): Promise<Outcome> {
    repeatable = null;
    const outcome = await run(plan);
    if (outcome !== "stale") {
      repeatable = { plan, field: text.peek() };
    }
    return outcome;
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
      found.value = [
        ...found.peek(),
        ...answer.data.candidates.filter((one) => !ahead.some((other) => sameEdition(one, other))),
      ];
      more.value = answer.data.more;
      page += 1;
      failure.value = nothingFound();
      persist();
    } else if (answer.kind === "notSignedIn" && signIn === signIns()) {
      onNotSignedIn();
    }
  }

  // The search of the device is shown again for the account that made it: at the start, and when that account is the owner.
  clearState();
  restore(owner.peek() ?? accountId.peek());
  let started = false;
  owner.subscribe((account) => {
    if (started) {
      clearState();
      restore(account);
    }
    started = true;
  });
  // A sign-out takes the search of the device with it.
  signedOut.subscribe((out) => {
    if (out) {
      forget();
    }
  });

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
        publisher: candidate.publisher ?? null,
        year: candidate.year ?? null,
        edition: editionOf(candidate),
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
      const field = text.peek().trim();
      const again = repeatedPlan(field);
      if (again !== null) {
        void runRecognised(again);
      } else if (asked !== null && aheadIsbn !== null && field === aheadIsbn) {
        // The field shows the ISBN that came first: repeat that search, with the text and the author that followed it.
        void run({ isbn: aheadIsbn, texts: [{ text: asked.text, language: language.peek(), author: author.peek() }], showUsed: false, followsLanguage: true });
      } else if (asked !== null && field !== "") {
        void search(field, author.peek());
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
