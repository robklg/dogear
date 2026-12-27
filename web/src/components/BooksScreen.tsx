import { createRef, type JSX } from "preact";
import { useId, useLayoutEffect } from "preact/hooks";

import type { Book, Logic } from "../logic";
import { fill, messages } from "../messages";
import { changeScreen } from "../motion";
import { ChallengeOnBooks } from "./ChallengeNote";
import { Button } from "./ui/Button";
import { Cover } from "./ui/Cover";
import { Icon } from "./ui/Icon";
import { Link } from "./ui/Link";
import { Status } from "./ui/Notice";
import { ScreenFrame } from "./ui/ScreenFrame";
import { Spine } from "./ui/Spine";
import { Statistics } from "./ui/Statistics";
import { UnsavedSessions } from "./UnsavedSessions";

// The book that the screen offers. A reader who chooses a spine hears which book it is,
// so the focus moves to its title once the title shows the book.
const offered = createRef<HTMLHeadingElement>();
const chosen: { id: string | null; left: string | null } = { id: null, left: null };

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
        <Cover
          url={logic.books.coverOf(book.id)}
          title={book.title}
          size="large"
          bookId={book.id}
          // The button's name says the same as the ribbon.
          marked={logic.unfinished.bookIds.value.has(book.id)}
        />
      </Button>
      <h2 ref={offered} tabIndex={-1}>
        {book.title}
      </h2>
      {book.author === undefined ? null : <p class="author">{book.author}</p>}
    </section>
  );
}

/**
 * The spine of a book, as the button that makes it current. The shelf says whether
 * the book was current until now: a spine alone does not render again when that changes.
 */
function SpineButton({ logic, book, left }: BookProps & { readonly left: boolean }): JSX.Element {
  const text = messages.value;
  const isMarked = logic.unfinished.bookIds.value.has(book.id);
  return (
    <Button
      variant="spine"
      name={fill(isMarked ? text.chooseUnfinishedBook : text.chooseBook, { title: book.title })}
      press={() => {
        changeScreen(() => {
          chosen.id = book.id;
          chosen.left = logic.books.current.peek()?.id ?? null;
          logic.books.choose(book.id);
        });
      }}
    >
      <Spine title={book.title} look={logic.spines.of(book)} bookId={book.id} left={left} marked={isMarked} />
    </Button>
  );
}

/** The books that are not finished, and as the last place of their shelf the way to add one. */
function OtherBooks({ logic }: { readonly logic: Logic }): JSX.Element {
  const { navigation, finishedBooks } = logic;
  const id = useId();
  const others = finishedBooks.others.value;
  return (
    <section class="shelf" aria-labelledby={others.length === 0 ? undefined : id}>
      {others.length === 0 ? null : <h2 id={id}>{messages.value.otherBooksTitle}</h2>}
      <ul class="spines">
        {others.map((book) => (
          <li key={book.id}>
            <SpineButton logic={logic} book={book} left={chosen.left === book.id} />
          </li>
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

function FinishedShelf({ logic }: { readonly logic: Logic }): JSX.Element | null {
  const id = useId();
  const finished = logic.finishedBooks.finished.value;
  return finished.length === 0 ? null : (
    <section class="shelf" aria-labelledby={id}>
      <h2 id={id}>{messages.value.finishedBooksTitle}</h2>
      <ul class="finished-books">
        {finished.map(({ book, statistics }) => (
          <li key={book.id}>
            <SpineButton logic={logic} book={book} left={chosen.left === book.id} />
            {statistics.length === 0 ? null : <Statistics statistics={statistics} />}
          </li>
        ))}
      </ul>
    </section>
  );
}

/** What the account has and its streak, as quiet lines of one block, each while there is something. */
function BalanceLines({ logic }: { readonly logic: Logic }): JSX.Element | null {
  const lines = [logic.balance.line.value, logic.balance.streak.value].flatMap((line) => line ?? []);
  return lines.length === 0 ? null : (
    <div>
      {lines.map(({ message, values }) => (
        <p key={message} class="hint">
          {fill(messages.value[message], values)}
        </p>
      ))}
    </div>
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
      <BalanceLines logic={logic} />
      <ChallengeOnBooks logic={logic} />
      <Status message={logic.view.booksNotice.value} />
      <UnsavedSessions logic={logic} />
      {book === null ? <Placeholder /> : <CurrentBook logic={logic} book={book} />}
      <OtherBooks logic={logic} />
      <FinishedShelf logic={logic} />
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
