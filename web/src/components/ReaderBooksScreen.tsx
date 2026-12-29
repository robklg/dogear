import type { JSX } from "preact";

import type { Line, Logic, ShownReaderBook } from "../logic";
import { fill, messages } from "../messages";
import { HouseholdNotice } from "./HouseholdScreen";
import { ReaderBook } from "./ReaderBook";
import { Link } from "./ui/Link";
import { Status } from "./ui/Notice";
import { ScreenFrame } from "./ui/ScreenFrame";

/** One sentence that a part of a screen says, or nothing. */
export function Sentence({ line, hint }: { readonly line: Line | null; readonly hint?: boolean }): JSX.Element | null {
  return line === null ? null : (
    <p class={hint === true ? "hint" : undefined}>{fill(messages.value[line.message], line.values)}</p>
  );
}

interface BookListProps {
  readonly books: readonly ShownReaderBook[];
  readonly href: string;
  readonly open: (bookId: string) => void;
  /** One lower where a page holds several screens, as the gallery does. */
  readonly level?: 2 | 3;
}

/** The books of a reader. It takes shown data, so the gallery draws it without a core server. */
export function BookList({ books, href, open, level = 2 }: BookListProps): JSX.Element {
  const text = messages.value;
  const Heading = level === 2 ? "h2" : "h3";
  return (
    <ul class="reader-books">
      {books.map((book) => (
        <li key={book.id}>
          <ReaderBook book={book} title={<Heading class="about">{book.title}</Heading>} />
          <Link
            href={href}
            name={fill(text.readerBookOpenOf, { title: book.title })}
            open={() => {
              open(book.id);
            }}
          >
            {text.readerBookOpen}
          </Link>
        </li>
      ))}
    </ul>
  );
}

function OfReader({ logic }: { readonly logic: Logic }): JSX.Element {
  const { navigation, readerBooks } = logic;
  const books = readerBooks.shown.value;
  return (
    <>
      <Status message={readerBooks.notice.value} />
      <Sentence line={readerBooks.hint.value} hint />
      <Sentence line={readerBooks.none.value} />
      {books === null ? null : (
        <BookList books={books} href={navigation.pathOf("readerBook")} open={readerBooks.choose} />
      )}
    </>
  );
}

/** The books of the chosen reader. */
export function ReaderBooksScreen({ logic }: { readonly logic: Logic }): JSX.Element {
  const text = messages.value;
  const { household, navigation } = logic;
  const reader = household.reader.value;
  return (
    <ScreenFrame
      title={reader === null ? text.roleReader : fill(text.readerBooksTitle, { name: reader.name })}
      back={navigation.back}
    >
      <HouseholdNotice household={household} />
      {reader === null ? null : <OfReader logic={logic} />}
    </ScreenFrame>
  );
}
