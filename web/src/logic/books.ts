import { computed, signal, type ReadonlySignal } from "@preact/signals";

import type { MessageKey } from "../messages";
import { createBackoff } from "./backoff";
import { failureMessage, rejectionMessage } from "./message-keys";
import type { Book, BookApi, NewBook, Scheduler } from "./ports";

// The functions are properties, so a component can pass one on as a handler.
export interface BookForm {
  readonly title: ReadonlySignal<string>;
  /** An ISO 639 code. */
  readonly language: ReadonlySignal<string>;
  /** The page count as the reader typed it. Empty when the reader left it out. */
  readonly pageCount: ReadonlySignal<string>;
  /** Whether a book waits for its answer. */
  readonly sending: ReadonlySignal<boolean>;
  /** What the button of the form says: what it does, or that a book is under way. */
  readonly action: ReadonlySignal<MessageKey>;
  /** Why the last book was not added, or null. */
  readonly failure: ReadonlySignal<MessageKey | null>;
  /** That the last book was added, or null. */
  readonly success: ReadonlySignal<MessageKey | null>;
  readonly changeTitle: (title: string) => void;
  readonly changeLanguage: (language: string) => void;
  readonly changePageCount: (pageCount: string) => void;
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
  /** What to say where the list has no books to show, or null. */
  readonly notice: ReadonlySignal<MessageKey | null>;
  readonly form: BookForm;
  /** The title of a book of the list, or null while the list does not hold the book. */
  readonly titleOf: (bookId: string | null) => string | null;
  /** Ask now for books that wait for a retry: when the network returns. */
  readonly wake: () => Promise<void>;
}

export interface BooksPorts {
  readonly api: BookApi;
  readonly scheduler: Scheduler;
  /** The account whose sign-in the core server confirmed, or null. */
  readonly accountId: ReadonlySignal<string | null>;
  /** The language that the form starts with, as an ISO 639 code. */
  readonly formLanguage: string;
  /** Called when the core server answers a request with "not signed in". */
  readonly onNotSignedIn: () => void;
}

type ListState = "loading" | "loaded" | "unreachable";

const listNotice: Readonly<Record<ListState, MessageKey | null>> = {
  loading: "booksLoading",
  loaded: "booksNone",
  unreachable: "booksUnreachable",
};

const WHOLE_NUMBER = /^\d+$/;

/**
 * The book of a form, or null when the page count is text that is no whole
 * number. The core server holds the bounds and refuses what lies outside them.
 */
export function newBookOf(title: string, language: string, pageCount: string): NewBook | null {
  const digits = pageCount.trim();
  if (digits === "") {
    return { title, language };
  }
  const count = Number(digits);
  return WHOLE_NUMBER.test(digits) && Number.isSafeInteger(count)
    ? { title, language, pageCount: count }
    : null;
}

export function createBooks({ api, scheduler, accountId, formLanguage, onNotSignedIn }: BooksPorts): Books {
  const list = signal<readonly Book[]>([]);
  const state = signal<ListState>("loading");
  const title = signal("");
  const language = signal(formLanguage);
  const pageCount = signal("");
  const sending = signal(false);
  const failure = signal<MessageKey | null>(null);
  const success = signal<MessageKey | null>(null);
  const retry = createBackoff(scheduler);
  // The account that the list and the form belong to: the one that signed in last.
  let owner: string | null = null;
  // Counts the changes of the sign-in. An answer "not signed in" to a request
  // of an earlier sign-in says nothing about the sign-in of now.
  let signIns = 0;
  // Counts the books that this page added or may have added. A list that
  // was asked for before such a book may lack it.
  let additions = 0;
  let loading: Promise<void> | null = null;

  function clearMessages(): void {
    failure.value = null;
    success.value = null;
  }

  function emptyForm(): void {
    title.value = "";
    language.value = formLanguage;
    pageCount.value = "";
  }

  async function ask(): Promise<void> {
    const asked = { signIn: signIns, additions };
    const answer = await api.listBooks();
    loading = null;
    if (accountId.peek() === null) {
      // The next sign-in asks again.
      return;
    }
    if (asked.signIn !== signIns || asked.additions !== additions) {
      // Asked under an earlier sign-in, or before a book was added.
      return load();
    }
    if (answer.kind === "confirmed") {
      retry.reset();
      list.value = answer.data;
      state.value = "loaded";
    } else if (answer.kind === "notSignedIn") {
      retry.reset();
      onNotSignedIn();
    } else {
      state.value = "unreachable";
      retry.later(() => void load());
    }
  }

  // One request for the list at a time.
  function load(): Promise<void> {
    loading ??= ask();
    return loading;
  }

  async function send(book: NewBook): Promise<void> {
    const asked = { owner, signIn: signIns };
    sending.value = true;
    const answer = await api.addBook(book);
    sending.value = false;
    if (asked.owner !== owner) {
      // The form is that of another account now.
      return;
    }
    failure.value = failureMessage(answer);
    if (answer.kind === "confirmed") {
      additions += 1;
      list.value = [...list.value.filter((other) => other.id !== answer.data.id), answer.data];
      success.value = "bookAdded";
      emptyForm();
    } else if (answer.kind === "unreachable" && accountId.peek() !== null) {
      // The core server may have added the book and its answer got lost. The
      // list shows it before the reader adds it a second time.
      additions += 1;
      void load();
    } else if (answer.kind === "notSignedIn" && asked.signIn === signIns) {
      onNotSignedIn();
    }
  }

  async function submit(): Promise<void> {
    if (sending.value) {
      return;
    }
    clearMessages();
    const book = newBookOf(title.value, language.value, pageCount.value);
    if (book === null) {
      failure.value = rejectionMessage.book_page_count_out_of_range;
    } else if (accountId.peek() === null) {
      // Nothing is sent before the core server has confirmed the sign-in.
      failure.value = "tryAgainLater";
    } else {
      await send(book);
    }
  }

  accountId.subscribe((signedIn) => {
    signIns += 1;
    retry.reset();
    if (signedIn === null) {
      return;
    }
    if (signedIn !== owner) {
      owner = signedIn;
      list.value = [];
      state.value = "loading";
      clearMessages();
      emptyForm();
    }
    void load();
  });

  return {
    list,
    notice: computed(() => (list.value.length > 0 ? null : listNotice[state.value])),
    form: {
      title,
      language,
      pageCount,
      sending,
      action: computed(() => (sending.value ? "addBookWaiting" : "addBookAction")),
      failure,
      success,
      changeTitle: (value) => {
        title.value = value;
      },
      changeLanguage: (value) => {
        language.value = value;
      },
      changePageCount: (value) => {
        pageCount.value = value;
      },
      clearMessages,
      submit,
    },
    titleOf: (bookId) => list.value.find((book) => book.id === bookId)?.title ?? null,
    wake: () => {
      retry.now();
      return loading ?? Promise.resolve();
    },
  };
}
