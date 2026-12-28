// The samples of the unknown words: the screen that names them, the questions about them and the collection.
import { signal } from "@preact/signals";
import type { JSX } from "preact";

import { CollectionView } from "../components/CollectionScreen";
import { Asked } from "../components/QuizScreen";
import { Status } from "../components/ui/Notice";
import { ScreenFrame } from "../components/ui/ScreenFrame";
import { Words, type WordsShown } from "../components/WordsScreen";
import type { CollectionWord, ShownQuestion, WordChip, WordChips } from "../logic";
import type { MessageKey } from "../messages";

const nothing = (): void => undefined;

function chips(way: WordChips["way"], heading: MessageKey | null, words: readonly (readonly [string, boolean])[], full = false): WordChips {
  return {
    way,
    heading,
    chips: words.map(([text, pressed]): WordChip => ({ text, way, pressed, unavailable: full && !pressed })),
  };
}

interface NamingSample {
  readonly title: string;
  readonly groups?: readonly WordChips[];
  readonly notice?: MessageKey;
  readonly photo?: boolean;
  readonly full?: boolean;
  readonly primary?: string;
}

function naming({ groups = [], notice, photo = true, full = false }: NamingSample): WordsShown["naming"] {
  return {
    hint: signal(photo ? "wordsHint" : "wordsHintWithoutPhoto"),
    notice: signal(notice ?? null),
    full: signal(full),
    groups: signal(groups),
    draft: signal(""),
    language: signal("en"),
    changeDraft: nothing,
    add: nothing,
    toggle: nothing,
  };
}

const suggestions: readonly WordChips[] = [
  chips("underlined", "wordsFound", [["beak", true]]),
  chips("suggested", "wordsSuggested", [["flattery", false], ["perched", false]]),
];

const namingSamples: readonly NamingSample[] = [
  { title: "Words while suggestions are awaited", notice: "wordsAwaited", primary: "I knew every word" },
  { title: "Words underlined and suggested", groups: suggestions },
  {
    title: "Words, five selected",
    full: true,
    groups: [
      chips("typed", null, [["morsel", true], ["glossy", true]], true),
      chips("underlined", "wordsFound", [["beak", true]], true),
      chips("suggested", "wordsSuggested", [["flattery", true], ["perched", true], ["cunning", false]], true),
    ],
  },
  { title: "Words without a suggestion", primary: "I knew every word" },
  { title: "Words without a photo", photo: false, primary: "I knew every word" },
];

const asked: ShownQuestion = {
  number: "4",
  count: "4",
  text: "What does “perched” mean here?",
  hint: null,
  aboutWord: { language: "en", meaning: null },
  options: [
    { text: "Sitting on a high place", mark: "none" },
    { text: "Very thirsty", mark: "none" },
    { text: "Singing loudly", mark: "none" },
  ],
  result: null,
  source: { message: "bookSaysPage", values: { page: "1" } },
  quote: "A crow sat perched in a tree with a piece of cheese.",
};
const answered: ShownQuestion = {
  ...asked,
  options: [
    { text: "Sitting on a high place", mark: "right" },
    { text: "Very thirsty", mark: "chosen" },
    { text: "Singing loudly", mark: "none" },
  ],
  result: { message: "answerWrong", values: { answer: "Sitting on a high place" } },
  aboutWord: {
    language: "en",
    meaning: { word: "perched", explanation: "Sitting high up, as a bird does on a branch.", isGeneral: false },
  },
};
/** A word that the app found on no page: no sentence of the book, before or after the answer. */
const general: ShownQuestion = {
  ...asked,
  text: "What does “lantern” mean?",
  options: [
    { text: "A lamp that you can carry", mark: "none" },
    { text: "Something to eat", mark: "none" },
    { text: "A kind of bird", mark: "none" },
  ],
  source: null,
  quote: null,
};
const generalAnswered: ShownQuestion = {
  ...general,
  options: [
    { text: "A lamp that you can carry", mark: "right" },
    { text: "Something to eat", mark: "chosen" },
    { text: "A kind of bird", mark: "none" },
  ],
  result: { message: "answerWrong", values: { answer: "A lamp that you can carry" } },
  aboutWord: {
    language: "en",
    meaning: {
      word: "lantern",
      explanation: "A lantern is a lamp that you can carry, with glass around its light.",
      isGeneral: true,
    },
  },
};
const questions: readonly (readonly [string, ShownQuestion])[] = [
  ["A word question", asked],
  ["A word question, answered", answered],
  [
    "A word question that is asked again",
    { ...asked, hint: "wordAgainHint", hintValues: { title: "The Fox and the Crow" } },
  ],
  [
    "A word question without an explanation, answered",
    { ...answered, hint: "wordAgainHintOther", aboutWord: { language: "en", meaning: null } },
  ],
  [
    "A word question, an explanation from before",
    {
      ...answered,
      aboutWord: {
        language: "en",
        meaning: {
          word: "perched",
          explanation: "This means sitting high up, as a bird does on a branch.",
          isGeneral: false,
        },
      },
    },
  ],
  [
    "A word question, a word that depends on another",
    {
      ...answered,
      text: "What does “drew” mean here?",
      options: [
        { text: "Pulled towards each other", mark: "right" },
        { text: "Made a picture of them", mark: "chosen" },
        { text: "Washed them", mark: "none" },
      ],
      result: { message: "answerWrong", values: { answer: "Pulled towards each other" } },
      quote: "When the night grew cold, the old owl drew the curtains and then drew the moon on them.",
      aboutWord: {
        language: "en",
        meaning: {
          word: "drew",
          explanation:
            "Here the first “drew” means that the owl pulled the curtains shut, because it stands with “curtains”.",
          isGeneral: false,
        },
      },
    },
  ],
  ["A word question about a general meaning", general],
  ["A word question about a general meaning, answered", generalAnswered],
  [
    "A word question about a general meaning, asked again",
    { ...general, hint: "wordAgainHint", hintValues: { title: "The Fox and the Crow" } },
  ],
];

function word(nth: number, text: string, over: Partial<CollectionWord> = {}): CollectionWord {
  const found = { id: String(nth), text, language: "en", learned: false, isGeneral: false };
  return { ...found, title: "The Fox and the Crow", ...over };
}

const words: readonly CollectionWord[] = [
  word(1, "perched", {
    learned: true,
    explanation: "Sitting high up, as a bird does on a branch.",
    quote: "A crow sat perched in a tree with a piece of cheese.",
  }),
  word(2, "flattery", {
    explanation: "Kind words that are said to get something.",
    quote: "The crow liked the fox's flattery.",
  }),
  word(3, "lantern", { explanation: "A lamp that you can carry, with glass around its light.", isGeneral: true }),
  word(4, "morsel"),
];

function Collection({ title, notice, shown }: { readonly title: string; readonly notice?: MessageKey; readonly shown?: boolean }): JSX.Element {
  return (
    <div class="window">
      <ScreenFrame title={title} back={nothing}>
        <Status message={notice ?? null} />
        {shown === true ? (
          <CollectionView
            shown={{ count: { message: "collectionCount", values: { learned: "1", total: "4" } }, words, more: true }}
            showMore={nothing}
            heading="h3"
          />
        ) : null}
      </ScreenFrame>
    </div>
  );
}

export function WordScreens(): JSX.Element {
  return (
    <>
      {namingSamples.map((sample) => (
        <div class="window" key={sample.title}>
          <ScreenFrame
            title={sample.title}
            back={nothing}
            later={nothing}
            primary={{ label: sample.primary ?? "Done", act: nothing }}
          >
            <Words naming={naming(sample)} heading="h3" />
          </ScreenFrame>
        </div>
      ))}
      {questions.map(([title, question]) => (
        <div class="window" key={title}>
          <ScreenFrame title={title} back={nothing}>
            <Asked question={question} choose={nothing} heading="h3" />
          </ScreenFrame>
        </div>
      ))}
      <Collection title="My words, learned and not" shown />
      <Collection title="My words, none yet" notice="collectionEmpty" />
      <Collection title="My words, out of reach" notice="collectionOffline" />
    </>
  );
}
