import type { JSX } from "preact";

import type { BookSearch } from "../logic";
import { fill, messages } from "../messages";
import { Cover } from "./Cover";
import { Alert } from "./Feedback";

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
        <label for="book-search">{text.findBookLabel}</label>
        <input
          id="book-search"
          type="text"
          autocomplete="off"
          aria-describedby="book-search-hint"
          value={search.text.value}
          onInput={(event) => {
            search.changeText(event.currentTarget.value);
          }}
        />
        <p id="book-search-hint" class="hint">
          {text.findBookHint}
        </p>
        <button type="submit" aria-disabled={search.searching.value}>
          {text[search.action.value]}
        </button>
        <Alert message={search.failure.value} />
      </form>
      {candidates.length === 0 ? null : (
        <ul class="candidates" aria-label={text.candidatesLabel}>
          {candidates.map((candidate, index) => (
            // The list is replaced as a whole, so a place identifies a candidate.
            <li key={index}>
              {candidate.coverUrl === null ? null : <Cover url={candidate.coverUrl} />}
              <span class="candidate">
                <span>{candidate.title}</span>
                {candidate.author === null ? null : <span class="author">{candidate.author}</span>}
              </span>
              <button
                type="button"
                aria-label={fill(text[candidate.choice], { title: candidate.title, author: candidate.author ?? "" })}
                onClick={() => {
                  search.choose(index);
                }}
              >
                {text.chooseCandidate}
              </button>
            </li>
          ))}
        </ul>
      )}
    </>
  );
}
