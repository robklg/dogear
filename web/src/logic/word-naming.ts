// The screen on which a reader names unknown words after the photos: the chips,
// the field and what the screen says. The words are held by the reading session
// on the device. The suggestions of the core server are asked for while the
// screen shows, and nothing waits for them.
import { computed, signal, type ReadonlySignal } from "@preact/signals";

import type { MessageKey } from "../messages";
import type { NamedWord, Scheduler, WordsApi, WordSuggestions, WordWay } from "./ports";
import { createRead } from "./read";
import type { Reading } from "./reading";
import type { Scanning } from "./scanning";
import type { Screen } from "./screen";
import { addTyped, deselectWord, isFull, isUsableWord, selectWord, underlineWords, wordKey } from "./unknown-words";

/** One word that the reader can select or deselect. */
export interface WordChip {
  readonly text: string;
  readonly way: WordWay;
  readonly pressed: boolean;
  /** Five words are selected, so no other can be. */
  readonly unavailable: boolean;
}

export interface WordChips {
  /** The way of its words. The words that the reader typed stand without a heading. */
  readonly way: WordWay;
  readonly heading: MessageKey | null;
  readonly chips: readonly WordChip[];
}

const HEADINGS: Readonly<Record<WordWay, MessageKey | null>> = {
  typed: null,
  underlined: "wordsFound",
  suggested: "wordsSuggested",
};

const WAYS: readonly WordWay[] = ["typed", "underlined", "suggested"];

// The functions are properties, so a component can pass one on as a handler.
export interface WordNaming {
  readonly hint: ReadonlySignal<MessageKey>;
  /** That suggestions are awaited, or null. */
  readonly notice: ReadonlySignal<MessageKey | null>;
  /** Whether no further word can be selected. */
  readonly full: ReadonlySignal<boolean>;
  /** The chips by the way of their words. A way without a word has no group. */
  readonly groups: ReadonlySignal<readonly WordChips[]>;
  /** What the reader has typed and not added. */
  readonly draft: ReadonlySignal<string>;
  /** The book language of the words, or null while the app does not know the book. */
  readonly language: ReadonlySignal<string | null>;
  readonly primaryLabel: ReadonlySignal<MessageKey>;
  readonly changeDraft: (text: string) => void;
  /** Select the typed word. A text that is no word stays in the field. */
  readonly add: () => void;
  readonly toggle: (chip: WordChip) => void;
  /** Go on to the hand-in. A word that still stands in the field is taken along. */
  readonly finish: () => void;
  /** Go back to the photos. */
  readonly back: () => void;
  /** Ask now for suggestions that wait for a retry: when the network returns. */
  readonly wake: () => Promise<void>;
}

export interface WordNamingPorts {
  readonly api: Pick<WordsApi, "suggestWords">;
  readonly scheduler: Scheduler;
  readonly reading: Pick<Reading, "session" | "changeWords" | "markWordsDone" | "markScanned">;
  readonly scanning: Pick<Scanning, "counted" | "sending" | "waitingSessions" | "changes">;
  readonly screen: ReadonlySignal<Screen>;
  readonly languageOf: (bookId: string) => string | null;
  /** Whether the core server confirmed the sign-in of the account of the reading session. */
  readonly maySend: ReadonlySignal<boolean>;
  readonly onNotSignedIn: () => void;
}

/** The words that the device holds of the shown reading session, selected or not. */
interface Held {
  readonly words: readonly NamedWord[];
  readonly leftOut: readonly string[];
}

/**
 * Each word once, under the way in which it is offered: a suggestion of the core server keeps its place, and a
 * word of the device that is no suggestion stands where it was named.
 */
function offeredWords(held: Held, suggestions: WordSuggestions | null): readonly NamedWord[] {
  const own: readonly NamedWord[] = [
    ...held.words,
    ...held.leftOut.map((text) => ({ text, way: "typed" as const })),
  ];
  const suggested: readonly NamedWord[] = [
    ...(suggestions?.underlined ?? []).map((text) => ({ text, way: "underlined" as const })),
    ...(suggestions?.suggested ?? []).map((text) => ({ text, way: "suggested" as const })),
  ];
  const offered = new Map<string, NamedWord>();
  for (const word of suggested) {
    const key = wordKey(word.text);
    if (!offered.has(key)) {
      offered.set(key, word);
    }
  }
  for (const word of own) {
    const key = wordKey(word.text);
    const suggestion = offered.get(key);
    offered.set(key, { text: word.text, way: suggestion?.way ?? word.way });
  }
  return [...offered.values()];
}

export function createWordNaming(ports: WordNamingPorts): WordNaming {
  const { reading, scanning } = ports;
  const shown = computed(() => {
    const session = reading.session.value;
    return session.kind === "awaitingSummary" ? session : null;
  });
  const sessionId = computed(() => shown.value?.id ?? null);
  const held = computed<Held>(() => ({
    words: shown.value?.words ?? [],
    leftOut: shown.value?.wordsLeftOut ?? [],
  }));

  const read = createRead<string, WordSuggestions>({
    scheduler: ports.scheduler,
    // Without a photo there is nothing to suggest, and a photo that waits may still add a page.
    key: computed(() => {
      const id = sessionId.value;
      const waiting = scanning.waitingSessions.value;
      const isDue =
        ports.screen.value === "nameWords" && scanning.counted.value && waiting !== null && id !== null && !waiting.has(id);
      return isDue ? id : null;
    }),
    maySend: ports.maySend,
    request: async (id) => ports.api.suggestWords(id),
    onNotSignedIn: ports.onNotSignedIn,
  });
  read.value.subscribe((suggestions) => {
    if (suggestions !== null && suggestions.underlined.length > 0) {
      reading.changeWords((choice) => underlineWords(choice, suggestions.underlined));
    }
  });
  let told = 0;
  scanning.changes.subscribe((changes) => {
    if (changes > told) {
      told = changes;
      void read.refresh();
    }
  });

  // What is typed belongs to one reading session.
  const typed = signal<{ readonly id: string | null; readonly text: string }>({ id: null, text: "" });
  const draft = computed(() => (typed.value.id === sessionId.value ? typed.value.text : ""));
  const offered = computed(() => offeredWords(held.value, read.value.value));
  const full = computed(() => isFull(held.value));

  // The order in which the chips of this page appeared, so that none moves when it is tapped.
  const places = new Map<string, number>();
  function placeOf(text: string): number {
    const key = `${String(sessionId.peek())} ${wordKey(text)}`;
    const place = places.get(key) ?? places.size;
    places.set(key, place);
    return place;
  }

  const groups = computed(() => {
    const selected = new Set(held.value.words.map(({ text }) => wordKey(text)));
    const isAtBound = full.value;
    const chips = offered.value.map(({ text, way }) => {
      const pressed = selected.has(wordKey(text));
      // Noted as it appears, so a typed word keeps its place.
      placeOf(text);
      return { text, way, pressed, unavailable: !pressed && isAtBound };
    });
    return WAYS.flatMap((way): WordChips[] => {
      const ofWay = chips.filter((chip) => chip.way === way);
      // The suggestions keep the order of the core server.
      const ordered =
        way === "typed" ? [...ofWay].sort((one, other) => placeOf(one.text) - placeOf(other.text)) : ofWay;
      return ofWay.length === 0 ? [] : [{ way, heading: HEADINGS[way], chips: ordered }];
    });
  });

  function changeDraft(text: string): void {
    typed.value = { id: sessionId.peek(), text };
  }

  function add(): void {
    const text = draft.peek();
    const words = offered.peek();
    const isHeld = held.peek().words.some((word) => wordKey(word.text) === wordKey(text));
    if (!isUsableWord(text) || (full.peek() && !isHeld)) {
      return;
    }
    placeOf(text);
    reading.changeWords((choice) => addTyped(choice, text, words));
    changeDraft("");
  }

  return {
    hint: computed(() => (scanning.counted.value ? "wordsHint" : "wordsHintWithoutPhoto")),
    notice: computed(() => {
      const isAsked = read.state.value.kind === "loading" || scanning.sending.value;
      return scanning.counted.value && read.value.value === null && isAsked ? "wordsAwaited" : null;
    }),
    full,
    groups,
    draft,
    language: computed(() => {
      const bookId = shown.value?.bookId;
      return bookId === undefined ? null : ports.languageOf(bookId);
    }),
    primaryLabel: computed(() =>
      held.value.words.length === 0 && !isUsableWord(draft.value) ? "wordsNoneAction" : "wordsDoneAction",
    ),
    changeDraft,
    add,
    toggle: ({ text, way, pressed }) => {
      reading.changeWords((choice) => (pressed ? deselectWord(choice, text) : selectWord(choice, { text, way })));
    },
    finish: () => {
      add();
      changeDraft("");
      reading.markWordsDone(true);
    },
    back: () => {
      reading.markScanned(false);
    },
    wake: read.wake,
  };
}
