/**
 * The style that names a book for motion: its cover and its spine move by the
 * same name, so each name stands once on a page. None without a book.
 */
export function movesAs(bookId: string | null | undefined): Readonly<Record<string, string>> {
  return bookId === undefined || bookId === null ? {} : { "--moves-as": `book-${bookId}` };
}
