import { createRef, type JSX } from "preact";
import { useLayoutEffect } from "preact/hooks";

import type { Book, Logic } from "../logic";
import { fill, messages } from "../messages";
import { changeScreen } from "../motion";
import { DeleteBook } from "./DeleteBook";
import { FinishBook } from "./FinishBook";
import { Button } from "./ui/Button";
import { Cover } from "./ui/Cover";
import { Icon } from "./ui/Icon";
import { Link } from "./ui/Link";
import { Status } from "./ui/Notice";
import { ScreenFrame } from "./ui/ScreenFrame";
import { UnsavedSessions } from "./UnsavedSessions";

// The book that the screen offers. A reader who chooses another cover hears which book it is,
// so the focus moves to its title once the title shows the book.
const offered = createRef<HTMLHeadingElement>();
const chosen: { id: string | null } = { id: null };

interface BookProps {
  readonly logic: Logic;
  readonly book: Book;
}

/** Go on with the current book, open its bookmark or start to read it: its cover and the primary action do the same. */
function opening(logic: Logic): () => void {
  return () => {
    changeScreen(logic.unfinished.open);
  };
}

function CurrentBook({ logic, book }: BookProps): JSX.Element {
  useLayoutEffect(() => {
    const wanted = chosen.id === book.id;
    chosen.id = null;
    if (wanted) {
      offered.current?.focus();
    }
  }, [book.id]);
  return (
    <section class="current-book">
      <Button variant="tile" name={fill(messages.value.openBook, { title: book.title })} press={opening(logic)}>
        <Cover url={logic.books.coverOf(book.id)} title={book.title} size="large" />
      </Button>
      <h2 ref={offered} tabIndex={-1}>
        {book.title}
      </h2>
      {book.author === undefined ? null : <p class="author">{book.author}</p>}
    </section>
  );
}

function Tile({ logic, book }: BookProps): JSX.Element {
  const text = messages.value;
  const isMarked = logic.unfinished.bookIds.value.has(book.id);
  return (
    <li>
      <Button
        variant="tile"
        name={fill(isMarked ? text.chooseUnfinishedBook : text.chooseBook, { title: book.title })}
        press={() => {
          chosen.id = book.id;
          logic.books.choose(book.id);
        }}
      >
        <Cover url={logic.books.coverOf(book.id)} title={book.title} size="tile" />
        {isMarked ? <span class="unfinished-mark" /> : null}
      </Button>
    </li>
  );
}

function OtherBooks({ logic }: { readonly logic: Logic }): JSX.Element {
  const { navigation, books } = logic;
  const others = books.others.value;
  return (
    <section class="shelf">
      {others.length === 0 ? null : <h2>{messages.value.otherBooksTitle}</h2>}
      <ul class="grid">
        {others.map((book) => (
          <Tile key={book.id} logic={logic} book={book} />
        ))}
        <li>
          <Link
            variant="tile"
            name={messages.value.addBookLink}
            href={navigation.pathOf("findBook")}
            open={() => {
              navigation.open("findBook");
            }}
          >
            <Icon name="add" />
          </Link>
        </li>
      </ul>
    </section>
  );
}

/** The place of the large book until the books are there: an empty cover, which says nothing. */
function Placeholder(): JSX.Element {
  return (
    <div class="current-book" aria-hidden="true">
      <Cover url={null} size="large" />
    </div>
  );
}

/** The covers to choose from, and below them the way to delete the current book. */
function Shelf({ logic, book }: { readonly logic: Logic; readonly book: Book | null }): JSX.Element {
  return (
    <>
      <OtherBooks logic={logic} />
      {book === null ? null : <DeleteBook key={book.id} logic={logic} bookId={book.id} />}
    </>
  );
}

function Books({ logic }: { readonly logic: Logic }): JSX.Element {
  const text = messages.value;
  const book = logic.books.current.value;
  const { label, name } = logic.unfinished.action.value;
  const primary =
    book === null
      ? undefined
      : { label: text[label], name: fill(text[name], { title: book.title }), act: opening(logic) };
  return (
    <ScreenFrame title={text.booksTitle} primary={primary}>
      <Status message={logic.view.booksNotice.value} />
      <UnsavedSessions logic={logic} />
      {book === null ? <Placeholder /> : <CurrentBook logic={logic} book={book} />}
      {book === null ? null : <FinishBook key={book.id} logic={logic} bookId={book.id} />}
      <Shelf logic={logic} book={book} />
    </ScreenFrame>
  );
}

/** The household has no books: the screen invites the reader to add the first. */
function FirstBook({ logic }: { readonly logic: Logic }): JSX.Element {
  const text = messages.value;
  const { navigation } = logic;
  return (
    <ScreenFrame
      title={text.booksTitle}
      primary={{
        label: text.addFirstBookAction,
        act: () => {
          navigation.open("findBook");
        },
      }}
    >
      <h2 class="invitation">{text.booksEmptyQuestion}</h2>
      <p class="hint">{text.booksNone}</p>
      <UnsavedSessions logic={logic} />
    </ScreenFrame>
  );
}

export function BooksScreen({ logic }: { readonly logic: Logic }): JSX.Element {
  return logic.books.empty.value ? <FirstBook logic={logic} /> : <Books logic={logic} />;
}
