import type { JSX } from "preact";

import type { Logic } from "../logic";
import { fill, messages } from "../messages";
import { HouseholdNotice } from "./HouseholdScreen";
import { ReaderBook } from "./ReaderBook";
import { Sentence } from "./ReaderBooksScreen";
import { ReaderDays } from "./ReaderDays";
import { Status } from "./ui/Notice";
import { ScreenFrame } from "./ui/ScreenFrame";

function OfBook({ logic }: { readonly logic: Logic }): JSX.Element {
  const { readerBooks, readerBookSessions } = logic;
  const book = readerBooks.book.value;
  return (
    <>
      <Status message={readerBooks.notice.value} />
      <Sentence line={readerBooks.bookHint.value} hint />
      {book === null ? null : <ReaderBook book={book} title={<p class="about">{book.title}</p>} />}
      <Status message={readerBookSessions.notice.value} />
      <ReaderDays
        heading="readerBookSessionsTitle"
        none="readerBookSessionsNone"
        tellsNoneAtAll
        shown={readerBookSessions.shown.value}
        earlier={readerBookSessions.earlier.value}
        showEarlier={readerBookSessions.showEarlier}
        href={logic.navigation.pathOf("readerBookSession")}
        open={(readingSessionId) => {
          logic.readerSession.choose(readingSessionId, "readerBookSession");
        }}
      />
    </>
  );
}

/** The title of the screen: that of the book, and while it is not known that of the books of the reader. */
function titleOf({ household, readerBooks }: Logic): string {
  const text = messages.value;
  const reader = household.reader.value;
  const unknown = reader === null ? text.roleReader : fill(text.readerBooksTitle, { name: reader.name });
  return readerBooks.book.value?.title ?? unknown;
}

/** The screen of one book of the chosen reader. */
export function ReaderBookScreen({ logic }: { readonly logic: Logic }): JSX.Element {
  const { household, navigation } = logic;
  const reader = household.reader.value;
  return (
    <ScreenFrame title={titleOf(logic)} back={navigation.back}>
      <HouseholdNotice household={household} />
      {reader === null ? null : <OfBook logic={logic} />}
    </ScreenFrame>
  );
}
