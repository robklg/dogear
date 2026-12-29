import { computed, signal, type ReadonlySignal } from "@preact/signals";

import type { MessageKey } from "../messages";
import { failureMessage, rejectionMessage } from "./message-keys";
import { createBookSearch, type BookSearch } from "./book-search";
import { createCurrentBook } from "./current-book";
import type { LanguageCode } from "./languages";
import type { Book, BookApi, Candidate, Clock, Covers, KeyValueStorage, NewBook, PhotoScaler, Scheduler } from "./ports";
import { createRead, type ReadState } from "./read";
import { forgetBooks, keepBooks, storedBooks } from "./stored-books";

// The functions are properties, so a component can pass one on as a handler.
export interface BookForm {
  readonly title: ReadonlySignal<string>;
  readonly language: ReadonlySignal<LanguageCode>;
  /**
   * The languages that the form offers: the book languages of the account, or
   * the language of the app while the account has none. The language of the
   * chosen candidate stands last when the account lacks it, for this book only.
   */
  readonly languages: ReadonlySignal<readonly LanguageCode[]>;
  /** The page count as the reader typed it. Empty when the reader left it out. */
  readonly pageCount: ReadonlySignal<string>;
  /** Who wrote the book, as the reader typed it. Empty when the reader left it out. */
  readonly author: ReadonlySignal<string>;
  /** Where the browser finds the cover that will be stored with the book, or null. */
  readonly coverUrl: ReadonlySignal<string | null>;
  /** The page counts that editions of the chosen candidate have, smallest first. Empty without a choice among them. */
  readonly pageCountChoices: ReadonlySignal<readonly number[]>;
  /** How often a candidate filled the form. A screen moves the focus to the form when it grows. */
  readonly fills: ReadonlySignal<number>;
  /** Whether a book waits for its answer. */
  readonly sending: ReadonlySignal<boolean>;
  /** What the button of the form says: what it does, or that a book is under way. */
  readonly action: ReadonlySignal<MessageKey>;
  /** Why the last book was not added, or null. */
  readonly failure: ReadonlySignal<MessageKey | null>;
  /** That the last book was added, or null. */
  readonly success: ReadonlySignal<MessageKey | null>;
  readonly changeTitle: (title: string) => void;
  readonly changeLanguage: (language: LanguageCode) => void;
  readonly changePageCount: (pageCount: string) => void;
  readonly changeAuthor: (author: string) => void;
  /** Put one of the page counts of `pageCountChoices` in the page count field. */
  readonly choosePageCount: (pageCount: number) => void;
  /** Add the book without the cover of its candidate. */
  readonly leaveOutCover: () => void;
  /**
   * Fill the form with what the candidate knows. A value that the candidate
   * lacks is what the reader typed; the cover and the page count choices are
   * those of the candidate.
   */
  readonly fillFrom: (candidate: Candidate) => void;
  /** Forget what the form said about the last book. The values stay. */
  readonly clearMessages: () => void;
  /**
   * Add the book of the form. The request is not idempotent, so it is sent
   * once: a failure leaves the values for the reader to try again.
   */
  readonly submit: () => Promise<void>;
}

export interface Books {
  /** The books of the household, in the order in which they were added. */
  readonly list: ReadonlySignal<readonly Book[]>;
  /** What to say where the list has no books to show and the household is not known to have none, or null. */
  readonly notice: ReadonlySignal<MessageKey | null>;
  /** Whether the list shows the books that the device kept, because the core server gives no answer. */
  readonly fromDevice: ReadonlySignal<boolean>;
  /** Whether the core server answered that the household has no books. */
  readonly empty: ReadonlySignal<boolean>;
  /** The book that the books screen offers to start, or null while the list has no books. */
  readonly current: ReadonlySignal<Book | null>;
  /** The books of the list but the current book, in the order in which they were added. */
  readonly others: ReadonlySignal<readonly Book[]>;
  /** Make a book of the list the current book. The device keeps the choice. */
  readonly choose: (bookId: string) => void;
  /** Take a book that the core server deleted off the list and off the device. */
  readonly drop: (bookId: string) => void;
  readonly form: BookForm;
  readonly search: BookSearch;
  /** That the last book was added, or null. The books screen tells it, until the reader leaves the books. */
  readonly added: ReadonlySignal<MessageKey | null>;
  /** Forget that a book was added. */
  readonly clearAdded: () => void;
  /**
   * Where the browser finds the cover of a book of the list. Null when the book has none, the list lacks it, or only
   * the core server has it and the sign-in is not confirmed.
   */
  readonly coverOf: (bookId: string | null) => string | null;
  /** The title of a book of the list, or null while the list does not hold the book. */
  readonly titleOf: (bookId: string | null) => string | null;
  /** The page count of a book of the list, or null. */
  readonly pageCountOf: (bookId: string | null) => number | null;
  /** The book language of a book of the list, or null. */
  readonly languageOf: (bookId: string) => string | null;
  /**
   * The names of the accounts that a book of another account belongs to, empty where nobody has it any more.
   * Null for a book of one's own, and for one that the list lacks.
   */
  readonly belongsTo: (bookId: string | null) => readonly string[] | null;
  /** Fill the form with a book of the list, to add it as one of the account. */
  readonly addAsOwn: (bookId: string) => void;
  /** Ask now for books that wait for a retry: when the network returns. */
  readonly wake: () => Promise<void>;
}

export interface BooksPorts {
  readonly api: BookApi;
  readonly covers: Covers;
  /** Scales the photo of a cover before it is sent. */
  readonly photos: PhotoScaler;
  /** Keeps the current book of each account. */
  readonly storage: KeyValueStorage;
  /** Dates the search that the device keeps. */
  readonly clock: Clock;
  readonly scheduler: Scheduler;
  /** The account whose sign-in the core server confirmed, or null. Requests leave under it. */
  readonly accountId: ReadonlySignal<string | null>;
  /** The account whose books the app shows: the one that is signed in, or signed in last while the app does not know. */
  readonly shownAccountId: ReadonlySignal<string | null>;
  /** Whether the core server left the check of the sign-in unanswered. */
  readonly unanswered: ReadonlySignal<boolean>;
  /** Called with the books whose cover the device keeps from here on. */
  readonly keepCovers: (bookIds: readonly string[]) => void;
  /** The books whose cover the device holds. */
  readonly keptCovers: ReadonlySignal<ReadonlySet<string>>;
  /** Whether the core server confirmed that nobody is signed in. A sign-in that is asked about again is no sign-out. */
  readonly signedOut: ReadonlySignal<boolean>;
  /** The language of the app. The form offers it while the account has no book languages. */
  readonly formLanguage: ReadonlySignal<LanguageCode>;
  /** The book languages of the signed-in account, the first one first. Empty while it has none or the app does not know it. */
  readonly bookLanguages: ReadonlySignal<readonly LanguageCode[]>;
  /** Called when the core server answers a request with "not signed in". */
  readonly onNotSignedIn: () => void;
  /** Called when a candidate or a book of another account filled the form: the reader checks it next. */
  readonly onCandidateChosen: () => void;
  /** Called when the core server added the book of the form. */
  readonly onBookAdded: () => void;
}

const listNotice: Readonly<Record<ReadState["kind"], MessageKey | null>> = {
  idle: "booksLoading",
  loading: "booksLoading",
  loaded: null,
  refused: "booksUnreachable",
  unreachable: "booksUnreachable",
};

const WHOLE_NUMBER = /^\d+$/;

/** What a person typed in the fields that a candidate may leave unfilled. */
interface Typed {
  readonly language: LanguageCode;
  readonly pageCount: string;
  readonly author: string;
}

/** What a form says, as the reader typed it. */
interface FormValues {
  readonly title: string;
  readonly language: LanguageCode;
  readonly pageCount: string;
  readonly author: string;
  readonly coverId: string | null;
  /** The book whose cover the new one gets. A form has this or `coverId`, never both. */
  readonly coverOfBook?: string | null;
}

/**
 * The book of a form, or null when the page count is text that is no whole
 * number. The core server holds the bounds and refuses what lies outside them.
 */
export function newBookOf({ title, language, pageCount, author, coverId, coverOfBook }: FormValues): NewBook | null {
  const digits = pageCount.trim();
  const count = Number(digits);
  if (digits !== "" && !(WHOLE_NUMBER.test(digits) && Number.isSafeInteger(count))) {
    return null;
  }
  return {
    title,
    language,
    ...(author.trim() === "" ? {} : { author }),
    ...(digits === "" ? {} : { pageCount: count }),
    ...(coverId === null ? {} : { coverId }),
    ...(coverOfBook === undefined || coverOfBook === null ? {} : { coverOfBook }),
  };
}

function sameValues(one: FormValues, other: FormValues): boolean {
  return (
    one.title === other.title &&
    one.language === other.language &&
    one.pageCount === other.pageCount &&
    one.author === other.author &&
    one.coverId === other.coverId &&
    one.coverOfBook === other.coverOfBook
  );
}

/** Every known page count once, the smallest first, when an edition other than the matching one has one. */
function choicesOf({ pageCount, otherPageCounts }: Candidate): readonly number[] {
  if (otherPageCounts.length === 0) {
    return [];
  }
  const known = pageCount === undefined ? otherPageCounts : [pageCount, ...otherPageCounts];
  return [...new Set(known)].sort((one, other) => one - other);
}

export function createBooks({
  api,
  covers,
  photos,
  storage,
  clock,
  scheduler,
  accountId,
  shownAccountId,
  unanswered,
  signedOut,
  formLanguage,
  bookLanguages,
  keepCovers,
  keptCovers,
  onNotSignedIn,
  onCandidateChosen,
  onBookAdded,
}: BooksPorts): Books {
  // The languages of the account, or the language of the app while it has none.
  const accountLanguages = computed(() =>
    bookLanguages.value.length > 0 ? bookLanguages.value : [formLanguage.value],
  );
  const defaultLanguage = computed(() => accountLanguages.value[0] ?? formLanguage.value);
  // The language that the candidate of the form is in. Where the account lacks it, it is offered for this book only.
  const candidateLanguage = signal<LanguageCode | null>(null);
  const languages = computed(() => {
    const extra = candidateLanguage.value;
    const own = accountLanguages.value;
    return extra === null || own.includes(extra) ? own : [...own, extra];
  });
  const title = signal("");
  const language = signal(defaultLanguage.peek());
  const pageCount = signal("");
  const author = signal("");
  // What a person put in the form. A candidate fills in what it knows, and what
  // it does not know is the person's, never that of an earlier candidate.
  const nothingTyped = (): Typed => ({ language: defaultLanguage.peek(), pageCount: "", author: "" });
  let typed = nothingTyped();
  const coverId = signal<string | null>(null);
  const coverOfBook = signal<string | null>(null);
  const pageCountChoices = signal<readonly number[]>([]);
  const fills = signal(0);
  const sending = signal(false);
  const failure = signal<MessageKey | null>(null);
  const success = signal<MessageKey | null>(null);
  const added = signal<MessageKey | null>(null);
  // The account that the list and the form belong to: the one that the app showed last.
  const owner = signal<string | null>(null);
  // Counts the changes of the sign-in. An answer "not signed in" to a request
  // of an earlier sign-in says nothing about the sign-in of now.
  let signIns = 0;
  const read = createRead({
    scheduler,
    key: owner,
    maySend: computed(() => accountId.value !== null),
    request: async () => api.listBooks(),
    onNotSignedIn,
    kept: {
      read: (account) => storedBooks(storage, account),
      write: (account, books) => {
        // A book whose answer comes after the sign-out puts nothing back on the device.
        if (signedOut.peek()) {
          return;
        }
        keepBooks(storage, account, books);
        keepCovers(books.flatMap(({ id, hasCover }) => (hasCover ? [id] : [])));
      },
    },
  });
  const list = computed(() => read.value.value ?? []);
  const outOfReach = computed(() => unanswered.value || read.state.value.kind === "unreachable");
  const currentBook = createCurrentBook({ storage, accountId: owner, list });

  function clearMessages(): void {
    failure.value = null;
    success.value = null;
  }

  function formValues(): FormValues {
    return {
      title: title.value,
      language: language.value,
      pageCount: pageCount.value,
      author: author.value,
      coverId: coverId.value,
      coverOfBook: coverOfBook.value,
    };
  }

  function emptyForm(): void {
    typed = nothingTyped();
    candidateLanguage.value = null;
    title.value = "";
    language.value = typed.language;
    pageCount.value = typed.pageCount;
    author.value = typed.author;
    coverId.value = null;
    coverOfBook.value = null;
    pageCountChoices.value = [];
  }

  function fillFrom(candidate: Candidate): void {
    title.value = candidate.title;
    author.value = candidate.author ?? typed.author;
    candidateLanguage.value = candidate.language ?? null;
    language.value = candidate.language ?? (accountLanguages.peek().includes(typed.language) ? typed.language : defaultLanguage.peek());
    pageCount.value = candidate.pageCount === undefined ? typed.pageCount : String(candidate.pageCount);
    coverId.value = candidate.coverId ?? null;
    coverOfBook.value = null;
    pageCountChoices.value = choicesOf(candidate);
    clearMessages();
    success.value = "bookFilled";
    fills.value += 1;
  }

  function addAsOwn(bookId: string): void {
    const book = list.peek().find((other) => other.id === bookId);
    if (book === undefined) {
      return;
    }
    // The form holds one book: nothing of another one stays in it.
    emptyForm();
    fillFrom({
      title: book.title,
      language: book.language,
      authors: [],
      otherPageCounts: [],
      ...(book.author === undefined ? {} : { author: book.author }),
      ...(book.pageCount === undefined ? {} : { pageCount: book.pageCount }),
    });
    coverOfBook.value = book.hasCover ? book.id : null;
    onCandidateChosen();
  }

  async function send(book: NewBook): Promise<void> {
    const asked = { owner: owner.peek(), signIn: signIns, values: formValues(), typed };
    const resetSearch = search.resetIfUnused();
    // What a person puts in the form from here on is for the next book.
    typed = nothingTyped();
    sending.value = true;
    const answer = await api.addBook(book);
    sending.value = false;
    if (asked.owner !== owner.peek()) {
      // The form is that of another account now.
      return;
    }
    failure.value = failureMessage(answer);
    const unchanged = sameValues(asked.values, formValues());
    if (answer.kind !== "confirmed" && unchanged) {
      typed = asked.typed;
    }
    if (answer.kind === "confirmed") {
      const addedBook = answer.data;
      // A list that was asked for before the book may lack it.
      read.update((books) => [...(books ?? []).filter((other) => other.id !== addedBook.id), addedBook]);
      added.value = "bookAdded";
      currentBook.choose(addedBook.id);
      if (unchanged) {
        emptyForm();
      }
      resetSearch();
      onBookAdded();
    } else if ((answer.kind === "unreachable" || answer.kind === "failed") && accountId.peek() !== null) {
      // The core server may have added the book and its answer got lost. The
      // list shows it before the reader adds it a second time.
      void read.refresh();
    } else if (answer.kind === "notSignedIn" && asked.signIn === signIns) {
      onNotSignedIn();
    }
  }

  async function submit(): Promise<void> {
    if (sending.value) {
      return;
    }
    clearMessages();
    added.value = null;
    const book = newBookOf(formValues());
    if (book === null) {
      failure.value = rejectionMessage.book_page_count_out_of_range;
    } else if (accountId.peek() === null) {
      // Nothing is sent before the core server has confirmed the sign-in.
      failure.value = "tryAgainLater";
    } else {
      await send(book);
    }
  }

  const search = createBookSearch({
    api,
    covers,
    photos,
    storage,
    clock,
    languages: accountLanguages,
    accountId,
    signedOut,
    owner,
    signIns: () => signIns,
    fill: (candidate) => {
      fillFrom(candidate);
      onCandidateChosen();
    },
    fillRecognition: ({ title, author, language }) => {
      fillFrom({
        title: title ?? "",
        authors: [],
        otherPageCounts: [],
        ...(author === undefined ? {} : { author }),
        ...(language === undefined ? {} : { language }),
      });
      onCandidateChosen();
    },
    onNotSignedIn,
  });

  // The book languages of the account, or the app language that stands in for
  // them, can change while the form is open. The form keeps the language of a
  // candidate and one that it still offers, and follows the first language when
  // the person has not chosen another.
  let firstLanguage = defaultLanguage.peek();
  languages.subscribe((offered) => {
    const first = defaultLanguage.peek();
    if (typed.language === firstLanguage) {
      typed = { ...typed, language: first };
    }
    const isOfCandidate = language.peek() === candidateLanguage.peek();
    if (!isOfCandidate && (language.peek() === firstLanguage || !offered.includes(language.peek()))) {
      language.value = first;
    }
    firstLanguage = first;
  });

  accountId.subscribe(() => {
    signIns += 1;
  });
  shownAccountId.subscribe((shown) => {
    if (shown !== null && shown !== owner.peek()) {
      owner.value = shown;
      clearMessages();
      added.value = null;
      emptyForm();
    }
  });
  // A sign-out takes the books and their covers off the device.
  signedOut.subscribe((out) => {
    const account = owner.peek();
    if (out && account !== null) {
      forgetBooks(storage, account);
      keepCovers([]);
    }
  });

  return {
    list,
    notice: computed(() => {
      if (list.value.length > 0) {
        return null;
      }
      return outOfReach.value ? "booksUnreachable" : listNotice[read.state.value.kind];
    }),
    fromDevice: computed(() => list.value.length > 0 && outOfReach.value),
    empty: computed(() => list.value.length === 0 && read.state.value.kind === "loaded"),
    current: currentBook.current,
    others: currentBook.others,
    choose: currentBook.choose,
    drop: (bookId) => {
      read.update((books) => (books ?? []).filter((book) => book.id !== bookId));
    },
    form: {
      title,
      language,
      languages,
      pageCount,
      author,
      coverUrl: computed(() => {
        if (coverOfBook.value !== null) {
          return covers.ofBook(coverOfBook.value);
        }
        return coverId.value === null ? null : covers.ofCandidate(coverId.value);
      }),
      pageCountChoices,
      fills,
      sending,
      action: computed(() => (sending.value ? "addBookWaiting" : "addBookAction")),
      failure,
      success,
      changeTitle: (value) => {
        title.value = value;
      },
      changeLanguage: (value) => {
        typed = { ...typed, language: value };
        language.value = value;
      },
      changePageCount: (value) => {
        typed = { ...typed, pageCount: value };
        pageCount.value = value;
      },
      changeAuthor: (value) => {
        typed = { ...typed, author: value };
        author.value = value;
      },
      choosePageCount: (value) => {
        pageCount.value = String(value);
      },
      leaveOutCover: () => {
        coverId.value = null;
        coverOfBook.value = null;
      },
      fillFrom,
      clearMessages,
      submit,
    },
    search,
    added,
    clearAdded: () => {
      added.value = null;
    },
    coverOf: (bookId) => {
      const book = list.value.find((other) => other.id === bookId);
      if (book?.hasCover !== true) {
        return null;
      }
      // Before the sign-in is confirmed a picture is asked of the device only. The
      // address that appears with the confirmation then loads the others.
      return accountId.value !== null || keptCovers.value.has(book.id) ? covers.ofBook(book.id) : null;
    },
    titleOf: (bookId) => list.value.find((book) => book.id === bookId)?.title ?? null,
    pageCountOf: (bookId) => list.value.find((book) => book.id === bookId)?.pageCount ?? null,
    languageOf: (bookId) => list.value.find((book) => book.id === bookId)?.language ?? null,
    belongsTo: (bookId) => list.value.find((book) => book.id === bookId)?.belongsTo ?? null,
    addAsOwn,
    wake: read.wake,
  };
}
