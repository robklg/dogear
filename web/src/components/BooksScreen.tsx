import { createRef, type JSX } from "preact";
import { useLayoutEffect } from "preact/hooks";

import type { Book, Logic } from "../logic";
import { fill, messages } from "../messages";
import { changeScreen } from "../motion";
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

/** Open the screen of the current book: its cover and the primary action do the same. */
function opening(logic: Logic): () => void {
  return () => {
    changeScreen(logic.unfinished.open);
  };
}

/** The ribbon on the cover of a book with an unfinished reading session. The name of its button says the same. */
function UnfinishedMark({ logic, book }: BookProps): JSX.Element | null {
  return logic.unfinished.bookIds.value.has(book.id) ? <span class="unfinished-mark" /> : null;
}

function CurrentBook({ logic, book }: BookProps): JSX.Element {
  useLayoutEffect(() => {
    const wanted = chosen.id === book.id;
    chosen.id = null;
    if (wanted) {
      offered.current?.focus();
    }
  }, [book.id]);
  const { name } = logic.unfinished.action.value;
  return (
    <section class="current-book">
      <Button variant="tile" name={fill(messages.value[name], { title: book.title })} press={opening(logic)}>
        <Cover url={logic.books.coverOf(book.id)} title={book.title} size="large" />
        <UnfinishedMark logic={logic} book={book} />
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
        <UnfinishedMark logic={logic} book={book} />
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

function Books({ logic }: { readonly logic: Logic }): JSX.Element {
  const text = messages.value;
  const book = logic.books.current.value;
  // The cover carries the title in its name, so each of the two buttons has a name of its own.
  const primary =
    book === null ? undefined : { label: text[logic.unfinished.action.value.label], act: opening(logic) };
  return (
    <ScreenFrame title={text.booksTitle} primary={primary}>
      <Status message={logic.view.booksNotice.value} />
      <UnsavedSessions logic={logic} />
      {book === null ? <Placeholder /> : <CurrentBook logic={logic} book={book} />}
      <OtherBooks logic={logic} />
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
