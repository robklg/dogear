import type { JSX } from "preact";
import { useEffect, useRef, useState } from "preact/hooks";

import { languageName, type CandidateChoice, type Logic } from "../logic";
import { fill, locale, messages } from "../messages";
import { CoverCamera, useCamera, Viewfinder, type Camera } from "./CoverCamera";
import { CoverView } from "./CoverView";
import { LanguageFlags } from "./LanguageFlags";
import { Button } from "./ui/Button";
import { Cover } from "./ui/Cover";
import { Chip } from "./ui/Chip";
import { TextField } from "./ui/Field";
import { Link } from "./ui/Link";
import { Alert, Status } from "./ui/Notice";
import { ScreenFrame } from "./ui/ScreenFrame";

/** Tells of each notification whether the element came into view with it, from out of view. */
function enteringView(): (entries: readonly { readonly isIntersecting: boolean }[]) => boolean {
  let visible = false;
  return (entries) => {
    const now = entries.at(-1)?.isIntersecting ?? visible;
    const entered = now && !visible;
    visible = now;
    return entered;
  };
}

/**
 * Presses the button of the next page by itself when it scrolls into view,
 * and only then: a page that failed waits for a press. A browser without the
 * observer leaves it to the reader.
 */
function useWhenVisible(act: () => void, enabled: boolean): { readonly ref: { current: HTMLButtonElement | null } } {
  const ref = useRef<HTMLButtonElement | null>(null);
  const latest = useRef({ act, enabled });
  latest.current = { act, enabled };
  useEffect(() => {
    const button = ref.current;
    if (button === null || typeof IntersectionObserver === "undefined") {
      return undefined;
    }
    const entering = enteringView();
    const observer = new IntersectionObserver((entries) => {
      if (entering(entries) && latest.current.enabled) {
        latest.current.act();
      }
    });
    observer.observe(button);
    return () => {
      observer.disconnect();
    };
  }, []);
  return { ref };
}

function MoreBooks({ logic }: { readonly logic: Logic }): JSX.Element {
  const text = messages.value;
  const { search } = logic.books;
  const { ref } = useWhenVisible(() => void search.loadMore(), search.moreFailure.value === null);
  const loading = search.loadingMore.value;
  return (
    <div>
      <Alert message={search.moreFailure.value} />
      <button
        ref={ref}
        type="button"
        class="quiet"
        aria-disabled={loading}
        onClick={() => void search.loadMore()}
      >
        {loading ? text.loadingMoreBooks : text.moreBooks}
      </button>
    </div>
  );
}

type Search = Logic["books"]["search"];

function AuthorChips({ search }: { readonly search: Search }): JSX.Element | null {
  const chips = search.authorChips.value;
  return chips.length === 0 ? null : (
    <div class="chips" role="group" aria-label={messages.value.authorChipsLabel}>
      {chips.map((chip) => (
        <Chip
          key={chip.name}
          label={chip.name}
          pressed={chip.pressed}
          press={() => {
            search.chooseAuthor(chip.name);
          }}
        />
      ))}
    </div>
  );
}

function About({ candidate }: { readonly candidate: CandidateChoice }): JSX.Element {
  return (
    <span class="about">
      <span>{candidate.title}</span>
      {candidate.author === null ? null : <span class="author">{candidate.author}</span>}
      {candidate.translator === null ? null : (
        <span class="author">{fill(messages.value.translatedBy, { translator: candidate.translator })}</span>
      )}
      <Edition candidate={candidate} />
    </span>
  );
}

/** The language, then the publisher and the year, where the catalogue names them. */
function Edition({ candidate }: { readonly candidate: CandidateChoice }): JSX.Element {
  return (
    <>
      {candidate.language === null ? null : <span class="author">{languageName(candidate.language, locale.value)}</span>}
      {candidate.edition === null ? null : <span class="author">{candidate.edition}</span>}
    </>
  );
}

/** The cover of a candidate, as the button that shows it across the screen. */
function CandidateCover({ url, title }: { readonly url: string; readonly title: string }): JSX.Element {
  const [shown, show] = useState(false);
  const button = useRef<HTMLButtonElement | null>(null);
  const wasShown = useRef(false);
  useEffect(() => {
    // The dialog is gone, so the focus can return to the button that opened it.
    if (wasShown.current && !shown) {
      button.current?.focus();
    }
    wasShown.current = shown;
  }, [shown]);
  return (
    <>
      <button
        ref={button}
        type="button"
        class="cover-button"
        aria-label={fill(messages.value.showCover, { title })}
        onClick={() => {
          show(true);
        }}
      >
        <Cover url={url} />
      </button>
      {shown ? (
        <CoverView
          url={url}
          title={title}
          close={() => {
            show(false);
          }}
        />
      ) : null}
    </>
  );
}

function CandidateItem({ search, index }: { readonly search: Search; readonly index: number }): JSX.Element | null {
  const text = messages.value;
  const candidate = search.candidates.value[index];
  if (candidate === undefined) {
    return null;
  }
  return (
    <li class="book">
      {candidate.coverUrl === null ? null : <CandidateCover url={candidate.coverUrl} title={candidate.title} />}
      <About candidate={candidate} />
      <Button
        name={fill(text[candidate.choice], { title: candidate.title, author: candidate.author ?? "" })}
        press={() => {
          search.choose(index);
        }}
      >
        {text.chooseCandidate}
      </Button>
    </li>
  );
}

function Candidates({ search }: { readonly search: Search }): JSX.Element | null {
  const candidates = search.candidates.value;
  return candidates.length === 0 ? null : (
    <ul aria-label={messages.value.candidatesLabel}>
      {candidates.map((_, index) => (
        // Pages are only appended, so a place identifies a candidate.
        <CandidateItem key={index} search={search} index={index} />
      ))}
    </ul>
  );
}

/** Offers to type the book where a photo or a split text found no candidate, with what was read. */
function TypeUnfound({ search }: { readonly search: Search }): JSX.Element | null {
  return search.unfound.value === null || search.candidates.value.length > 0 ? null : (
    <Button press={search.typeUnfound}>{messages.value.typeBookAction}</Button>
  );
}

/** The open camera takes the screen, and the primary action takes the photo. */
function CameraScreen({ camera }: { readonly camera: Camera }): JSX.Element {
  const text = messages.value;
  return (
    <ScreenFrame
      title={text.findBookTitle}
      primary={{ label: text.takePhotoAction, act: camera.take, waiting: !camera.ready }}
    >
      <Viewfinder camera={camera} label={text.coverCameraLabel} />
    </ScreenFrame>
  );
}

function SearchScreen({ logic, camera }: { readonly logic: Logic; readonly camera: Camera }): JSX.Element {
  const text = messages.value;
  const { navigation, books } = logic;
  const { search } = books;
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
      <CoverCamera camera={camera} />
      <LanguageFlags search={search} />
      <Status message={search.recognising.value ? "recognisingStatus" : null} />
      <Alert message={search.recognitionFailure.value} />
      <Alert message={search.failure.value} />
      <TypeUnfound search={search} />
      <AuthorChips search={search} />
      <Candidates search={search} />
      {search.more.value ? <MoreBooks logic={logic} /> : null}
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

export function FindBookScreen({ logic }: { readonly logic: Logic }): JSX.Element {
  const camera = useCamera(() => (photo) => {
    if (photo !== null) {
      void logic.books.search.searchPhoto(photo);
    }
  });
  return camera.shown === "starting" || camera.shown === "viewfinder" ? (
    <CameraScreen camera={camera} />
  ) : (
    <SearchScreen logic={logic} camera={camera} />
  );
}
