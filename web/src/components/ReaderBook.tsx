import type { ComponentChildren, JSX } from "preact";

import type { ShownFigure, ShownReaderBook } from "../logic";
import { fill, messages } from "../messages";
import { Cover } from "./ui/Cover";
import { Statistics } from "./ui/Statistics";

function Value({ value }: { readonly value: string | null }): JSX.Element {
  return value === null ? (
    <td>
      <span role="img" aria-label={messages.value.readerFiguresDash}>
        {messages.value.readerFiguresDashSign}
      </span>
    </td>
  ) : (
    <td>{value}</td>
  );
}

function Figures({ figures }: { readonly figures: readonly ShownFigure[] }): JSX.Element {
  const text = messages.value;
  return (
    <table class="figures">
      <caption>{text.readerFiguresTitle}</caption>
      <thead>
        <tr>
          <td />
          <th scope="col">{text.readerFiguresBook}</th>
          <th scope="col">{text.readerFiguresUsual}</th>
        </tr>
      </thead>
      <tbody>
        {figures.map(({ key, name, book, usual }) => (
          <tr key={key}>
            <th scope="row">{text[name]}</th>
            <Value value={book} />
            <Value value={usual} />
          </tr>
        ))}
      </tbody>
    </table>
  );
}

/** How the reading of the book goes: what was read, and the figures beside the usual ones. */
function Reading({ book }: { readonly book: ShownReaderBook }): JSX.Element {
  const text = messages.value;
  if (!book.read) {
    return <p>{text.readerBookNothing}</p>;
  }
  return (
    <>
      <Statistics statistics={book.statistics} />
      {book.figures.length === 0 ? <p class="hint">{text.readerFiguresNone}</p> : <Figures figures={book.figures} />}
      {book.missing ? <p class="hint">{text.readerFiguresMissing}</p> : null}
    </>
  );
}

interface ReaderBookProps {
  readonly book: ShownReaderBook;
  /** The title of the book as the screen places it: a heading in a list, plain text under the title of its screen. */
  readonly title: ComponentChildren;
}

/** A book of a reader, on the list of their books and on its own screen. */
export function ReaderBook({ book, title }: ReaderBookProps): JSX.Element {
  const { cover, author, place } = book;
  return (
    <div class="part reader-book">
      <div class="session-book">
        <Cover url={cover} title={book.title} />
        <div>
          {title}
          {author === null ? null : <p class="author">{author}</p>}
          {place === null ? null : <p>{fill(messages.value[place.message], place.values)}</p>}
        </div>
      </div>
      <Reading book={book} />
    </div>
  );
}
