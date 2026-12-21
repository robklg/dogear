import type { JSX } from "preact";

import type { Logic } from "../logic";
import { fill, messages } from "../messages";
import { Button } from "./ui/Button";
import { Cover } from "./ui/Cover";
import { Icon } from "./ui/Icon";
import { Link } from "./ui/Link";
import { Status } from "./ui/Notice";
import { ScreenFrame } from "./ui/ScreenFrame";

export function BooksScreen({ logic }: { readonly logic: Logic }): JSX.Element {
  const text = messages.value;
  const { navigation } = logic;
  return (
    <ScreenFrame title={text.booksTitle}>
      <Status message={logic.books.notice.value} />
      <ul>
        {logic.books.list.value.map((book) => {
          const coverUrl = logic.books.coverOf(book.id);
          return (
            <li key={book.id} class="book">
              {coverUrl === null ? null : <Cover url={coverUrl} />}
              <span class="about">{book.title}</span>
              <Button
                name={fill(text.startReadingBook, { title: book.title })}
                press={() => {
                  logic.reading.start(book.id);
                }}
              >
                {text.startReading}
              </Button>
            </li>
          );
        })}
      </ul>
      <Link
        href={navigation.pathOf("findBook")}
        open={() => {
          navigation.open("findBook");
        }}
      >
        <Icon name="add" />
        {text.addBookLink}
      </Link>
    </ScreenFrame>
  );
}
