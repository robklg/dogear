import type { JSX } from "preact";

import type { Logic } from "../logic";
import { fill, messages } from "../messages";
import { Button } from "./ui/Button";
import { Cover } from "./ui/Cover";
import { TextField } from "./ui/Field";
import { Link } from "./ui/Link";
import { Alert } from "./ui/Notice";
import { ScreenFrame } from "./ui/ScreenFrame";

export function FindBookScreen({ logic }: { readonly logic: Logic }): JSX.Element {
  const text = messages.value;
  const { navigation, books } = logic;
  const { search } = books;
  const candidates = search.candidates.value;
  return (
    <ScreenFrame
      title={text.findBookTitle}
      back={navigation.back}
      primary={{
        label: text[search.action.value],
        act: () => void search.find(),
        waiting: search.searching.value,
        sendsFields: true,
      }}
    >
      <TextField
        label={text.findBookLabel}
        hint={text.findBookHint}
        autocomplete="off"
        value={search.text.value}
        onChange={search.changeText}
      />
      <Alert message={search.failure.value} />
      {candidates.length === 0 ? null : (
        <ul aria-label={text.candidatesLabel}>
          {candidates.map((candidate, index) => (
            // The list is replaced as a whole, so a place identifies a candidate.
            <li key={index} class="book">
              {candidate.coverUrl === null ? null : <Cover url={candidate.coverUrl} />}
              <span class="about">
                <span>{candidate.title}</span>
                {candidate.author === null ? null : <span class="author">{candidate.author}</span>}
              </span>
              <Button
                name={fill(text[candidate.choice], { title: candidate.title, author: candidate.author ?? "" })}
                press={() => {
                  search.choose(index);
                }}
              >
                {text.chooseCandidate}
              </Button>
            </li>
          ))}
        </ul>
      )}
      <Link
        variant="text"
        href={navigation.pathOf("checkBook")}
        open={() => {
          navigation.open("checkBook");
        }}
      >
        {text.typeBookLink}
      </Link>
    </ScreenFrame>
  );
}
