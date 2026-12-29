import type { ComponentChildren, JSX } from "preact";

import type { Book, Logic, ShownBookmark } from "../logic";
import { fill, messages } from "../messages";
import { changeScreen } from "../motion";
import { AddAsOwn, isOwnCurrent, WhoseBook } from "./BookOfAnother";
import { ChallengeNote } from "./ChallengeNote";
import { DeleteBook } from "./DeleteBook";
import { FinishBook, FinishedNote } from "./FinishBook";
import { ReadingTime } from "./ReadingTime";
import { Button } from "./ui/Button";
import { Cover } from "./ui/Cover";
import { EndActions } from "./ui/EndActions";
import { Status } from "./ui/Notice";
import { ScreenFrame, type PrimaryAction } from "./ui/ScreenFrame";
import { Statistics } from "./ui/Statistics";
import { goOn, UnfinishedSessions } from "./UnfinishedSessions";

/** When the reader last read in the book, how long, and what the reader read. */
function LastTime({ logic, shown }: { readonly logic: Logic; readonly shown: ShownBookmark }): JSX.Element {
  const text = messages.value;
  const { moment, readFor, time, retelling, notice, score } = shown;
  return (
    <section>
      <h2>{text.bookLastTime}</h2>
      <p class="hint">{moment}</p>
      <p class="hint">{fill(text[readFor.message], readFor.values)}</p>
      <ReadingTime logic={logic} time={time} />
      {score === null ? null : <p>{fill(text[score.message], score.values)}</p>}
      {retelling === null ? null : <p>{retelling}</p>}
      <Status message={notice} />
    </section>
  );
}

/** The page that the reader is at. */
function Place({ page }: { readonly page: ShownBookmark["page"] | undefined }): JSX.Element | null {
  return page === null || page === undefined ? null : <p>{fill(messages.value[page.message], page.values)}</p>;
}

interface BookProps {
  readonly logic: Logic;
  readonly book: Book;
}

/** The cover of the book, its author and the page that the reader is at. The heading of the screen is its title. */
function AboutBook({ logic, book }: BookProps): JSX.Element {
  return (
    <div class="session-book">
      <Cover url={logic.books.coverOf(book.id)} title={book.title} bookId={book.id} />
      <div class="about">
        {book.author === undefined ? null : <p class="author">{book.author}</p>}
        <WhoseBook names={logic.books.belongsTo(book.id)} />
        <Place page={logic.bookmarks.shown.value?.page} />
      </div>
    </div>
  );
}

/** What the reader put into the book, once the core server has told. */
function SoFar({ logic }: { readonly logic: Logic }): JSX.Element | null {
  const statistics = logic.bookProgress.statistics.value;
  return statistics.length === 0 ? null : (
    <section class="part">
      <h2>{messages.value.bookSoFar}</h2>
      <Statistics statistics={statistics} />
    </section>
  );
}

/** The way to the questions of the last reading session, while one waits for its answer. */
function OpenQuestions({ logic }: { readonly logic: Logic }): JSX.Element | null {
  if (logic.bookmarks.shown.value?.hasOpenQuestions !== true) {
    return null;
  }
  return (
    <Button
      press={() => {
        logic.navigation.open("questions");
      }}
    >
      {messages.value.answerQuestionsAction}
    </Button>
  );
}

/**
 * Start to read, or go on where a reading session is unfinished. Each of several has its own way on. A book of
 * another account has no start.
 */
function primaryOf(logic: Logic, title: string, isOwn: boolean): PrimaryAction | undefined {
  const text = messages.value;
  const { sessions, only } = logic.unfinished;
  if (only.value !== null) {
    return { label: text.goOnAction, act: goOn(logic, only.value) };
  }
  return sessions.value.length > 0 || !isOwn
    ? undefined
    : {
        label: text.startReading,
        name: fill(text.startReadingBook, { title }),
        act: () => {
          changeScreen(logic.bookmarks.start);
        },
      };
}

/**
 * The line about a challenge of a speed. It stands above the action to start, where it is in sight before the reader
 * reads (SCREEN-079), so a book without a start has none.
 */
function noteOf(logic: Logic, isOwn: boolean): JSX.Element | null {
  return isOwn ? <ChallengeNote line={logic.challenge.bookLine.value} /> : null;
}

interface PartsProps extends BookProps {
  /** What the reader should know before they start a new reading session beside unfinished ones. */
  readonly beforeStart: ComponentChildren;
}

function Parts({ logic, book, beforeStart }: PartsProps): JSX.Element {
  const last = logic.bookmarks.shown.value;
  return (
    <>
      <AboutBook logic={logic} book={book} />
      {logic.finishedBooks.isFinished(book.id) ? <FinishedNote open={logic.celebration.open} /> : null}
      <UnfinishedSessions logic={logic} beforeStart={beforeStart} />
      {logic.books.belongsTo(book.id) === null ? null : (
        <AddAsOwn
          add={() => {
            changeScreen(() => {
              logic.books.addAsOwn(book.id);
            });
          }}
        />
      )}
      <SoFar logic={logic} />
      {last === null ? null : <LastTime logic={logic} shown={last} />}
      <OpenQuestions logic={logic} />
      <EndActions>
        <FinishBook logic={logic} bookId={book.id} />
        <DeleteBook logic={logic} bookId={book.id} />
      </EndActions>
    </>
  );
}

/** The current book, and everything that a reader does with it. */
export function BookScreen({ logic }: { readonly logic: Logic }): JSX.Element {
  const book = logic.books.current.value;
  const title = book?.title ?? messages.value.bookScreenTitle;
  const isOwn = isOwnCurrent(logic);
  const note = noteOf(logic, isOwn);
  return (
    <ScreenFrame title={title} back={logic.navigation.back} primary={primaryOf(logic, title, isOwn)} warning={note}>
      {book === null ? null : <Parts logic={logic} book={book} beforeStart={note} />}
    </ScreenFrame>
  );
}
