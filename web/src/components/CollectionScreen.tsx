import type { JSX } from "preact";

import type { CollectionWord, Logic, ShownCollection } from "../logic";
import { fill, messages } from "../messages";
import { GeneralNote } from "./QuizScreen";
import { Button } from "./ui/Button";
import { Status } from "./ui/Notice";
import { ScreenFrame } from "./ui/ScreenFrame";

/** The level of the heading of a word: one lower where a page holds several screens, as the gallery does. */
type Heading = "h2" | "h3";

/** Where the word was read: the sentence and the book, as far as they are known. */
function WhereRead({ word }: { readonly word: CollectionWord }): JSX.Element {
  return (
    <>
      {word.quote === undefined ? null : <blockquote lang={word.language}>{word.quote}</blockquote>}
      {word.title === null ? null : <p class="hint">{word.title}</p>}
    </>
  );
}

function Word({ word, heading: Title }: { readonly word: CollectionWord; readonly heading: Heading }): JSX.Element {
  const text = messages.value;
  return (
    <li class="word">
      <Title class="word-name">
        <span lang={word.language}>{word.text}</span>
        {word.learned ? <span class="hint">{text.collectionLearned}</span> : null}
      </Title>
      <p>{word.explanation ?? text.collectionUnexplained}</p>
      <GeneralNote isGeneral={word.isGeneral} />
      <WhereRead word={word} />
    </li>
  );
}

interface CollectionViewProps {
  readonly shown: ShownCollection;
  readonly showMore: () => void;
  readonly heading?: Heading;
}

/** The words as they show. It takes shown data, so the gallery draws it without a core server. */
export function CollectionView({ shown, showMore, heading = "h2" }: CollectionViewProps): JSX.Element {
  const text = messages.value;
  return (
    <>
      <p>{fill(text[shown.count.message], shown.count.values)}</p>
      <ul class="words">
        {shown.words.map((word) => (
          <Word key={word.id} word={word} heading={heading} />
        ))}
      </ul>
      {shown.more ? <Button press={showMore}>{text.collectionMoreAction}</Button> : null}
    </>
  );
}

export function CollectionScreen({ logic }: { readonly logic: Logic }): JSX.Element {
  const { collection, navigation } = logic;
  const shown = collection.shown.value;
  return (
    <ScreenFrame title={messages.value.collectionTitle} back={navigation.back}>
      <Status message={collection.notice.value} />
      {shown === null ? null : <CollectionView shown={shown} showMore={collection.showMore} />}
    </ScreenFrame>
  );
}
