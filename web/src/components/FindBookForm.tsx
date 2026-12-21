import type { JSX } from "preact";

import type { BookSearch } from "../logic";
import { fill, messages } from "../messages";
import { Button } from "./ui/Button";
import { Cover } from "./ui/Cover";
import { TextField } from "./ui/Field";
import { Alert } from "./ui/Notice";

export function FindBookForm({ search }: { readonly search: BookSearch }): JSX.Element {
  const text = messages.value;
  const candidates = search.candidates.value;
  return (
    <>
      <form
        aria-labelledby="find-book-title"
        onSubmit={(event) => {
          event.preventDefault();
          void search.find();
        }}
      >
        <h2 id="find-book-title">{text.findBookTitle}</h2>
        <TextField
          label={text.findBookLabel}
          hint={text.findBookHint}
          autocomplete="off"
          value={search.text.value}
          onChange={search.changeText}
        />
        <Button sendsForm waiting={search.searching.value}>
          {text[search.action.value]}
        </Button>
        <Alert message={search.failure.value} />
      </form>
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
    </>
  );
}
