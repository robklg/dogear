// The collection: the unknown words of the signed-in account. The core server
// gives them a page at a time, asked for only while the screen shows. The device
// keeps nothing of them.
import { computed, signal, type ReadonlySignal } from "@preact/signals";

import type { MessageKey } from "../messages";
import { numberAsFigure } from "./format";
import type { Answer, Scheduler, UnknownWord, UnknownWordPage, WordsApi } from "./ports";
import type { Line } from "./progress";
import { createRead } from "./read";

/** One word of the collection, as the screen shows it. */
export interface CollectionWord {
  readonly id: string;
  readonly text: string;
  readonly language: string;
  readonly learned: boolean;
  /** Missing while the word has none. */
  readonly explanation?: string;
  readonly quote?: string;
  /** Whether the explanation is a general one: the app found the word on no page. */
  readonly isGeneral: boolean;
  /** The title of its book, or null where the device does not know it. */
  readonly title: string | null;
}

export interface ShownCollection {
  /** How many words the reader has, and how many are learned. */
  readonly count: Line;
  readonly words: readonly CollectionWord[];
  /** Whether there are further words to show. */
  readonly more: boolean;
}

// The functions are properties, so a component can pass one on as a handler.
export interface Collection {
  /** Whether the app bar leads to the collection: the account practises vocabulary. */
  readonly offered: ReadonlySignal<boolean>;
  /** Null while the core server has told no word. */
  readonly shown: ReadonlySignal<ShownCollection | null>;
  /** What to say of the collection, or null. */
  readonly notice: ReadonlySignal<MessageKey | null>;
  readonly showMore: () => void;
  /** Ask once more: when the network returns. */
  readonly wake: () => Promise<void>;
}

export interface CollectionPorts {
  readonly api: Pick<WordsApi, "listUnknownWords">;
  readonly scheduler: Scheduler;
  readonly accountId: ReadonlySignal<string | null>;
  readonly goals: ReadonlySignal<readonly string[]>;
  /** Whether the collection is on the screen. */
  readonly shown: ReadonlySignal<boolean>;
  /** Whether the core server confirmed the sign-in of that account. */
  readonly maySend: ReadonlySignal<boolean>;
  /** Whether the core server left the check of the sign-in unanswered. */
  readonly unanswered: ReadonlySignal<boolean>;
  readonly titleOf: (bookId: string) => string | null;
  readonly locale: ReadonlySignal<string>;
  readonly onNotSignedIn: () => void;
}

function wordOf(word: UnknownWord, titleOf: CollectionPorts["titleOf"]): CollectionWord {
  const { id, text, language, learned, explanation, quote, bookId } = word;
  return {
    id,
    text,
    language,
    learned,
    ...(explanation === undefined ? {} : { explanation }),
    ...(quote === undefined ? {} : { quote }),
    isGeneral: explanation !== undefined && quote === undefined,
    title: titleOf(bookId),
  };
}

export function createCollection(ports: CollectionPorts): Collection {
  const pages = signal(1);

  // Every page that is shown is asked for again, because a new word moves the others on by one.
  async function request(): Promise<Answer<UnknownWordPage>> {
    let words: readonly UnknownWord[] = [];
    for (let page = 1; ; page += 1) {
      const answer = await ports.api.listUnknownWords(page);
      if (answer.kind !== "confirmed") {
        return answer;
      }
      words = [...words, ...answer.data.words];
      if (page >= pages.peek() || words.length >= answer.data.total) {
        return { kind: "confirmed", data: { ...answer.data, words } };
      }
    }
  }

  const read = createRead<string, UnknownWordPage>({
    scheduler: ports.scheduler,
    key: ports.accountId,
    maySend: computed(() => ports.maySend.value && ports.shown.value),
    request,
    onNotSignedIn: ports.onNotSignedIn,
  });
  ports.accountId.subscribe(() => {
    pages.value = 1;
  });

  const shown = computed((): ShownCollection | null => {
    const value = read.value.value;
    if (value === null || value.total === 0) {
      return null;
    }
    const { words, total, learned } = value;
    const locale = ports.locale.value;
    return {
      count: {
        message: "collectionCount",
        values: { learned: numberAsFigure(learned, locale), total: numberAsFigure(total, locale) },
      },
      words: words.map((word) => wordOf(word, ports.titleOf)),
      more: words.length < total,
    };
  });

  return {
    offered: computed(() => ports.goals.value.includes("vocabulary")),
    shown,
    notice: computed(() => {
      const { kind } = read.state.value;
      if (kind === "unreachable" || kind === "refused" || (read.value.value === null && ports.unanswered.value)) {
        return "collectionOffline";
      }
      return read.value.value?.total === 0 ? "collectionEmpty" : null;
    }),
    showMore: () => {
      pages.value += 1;
      void read.refresh();
    },
    wake: async () => (read.state.peek().kind === "loaded" ? read.refresh() : read.wake()),
  };
}
