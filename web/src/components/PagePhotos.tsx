import type { JSX } from "preact";

import type { Logic, PagePhoto } from "../logic";
import { fill, messages } from "../messages";
import { Button } from "./ui/Button";

function Photo({
  logic,
  photo,
  nth,
}: {
  readonly logic: Logic;
  readonly photo: PagePhoto;
  readonly nth: number;
}): JSX.Element {
  const text = messages.value;
  const number = String(nth);
  return (
    <li class={photo.failed ? "page-photo alert" : "page-photo"}>
      <p>
        {fill(text.photoNumber, { number })} {fill(text[photo.message], { words: photo.words })}
      </p>
      {photo.retry ? (
        <Button
          name={fill(text.sendPhotoAgainNamed, { number })}
          press={() => {
            logic.scanning.retry(photo.id);
          }}
        >
          {text.sendPhotoAgain}
        </Button>
      ) : null}
      {photo.failed ? (
        <Button
          variant="text"
          name={fill(text.removePhotoNamed, { number })}
          press={() => {
            logic.scanning.remove(photo.id);
          }}
        >
          {text.removePhoto}
        </Button>
      ) : null}
    </li>
  );
}

/** The photos of the pages with what became of each, numbered in the order in which they were taken. */
export function PagePhotos({
  logic,
  photos,
}: {
  readonly logic: Logic;
  readonly photos: readonly PagePhoto[];
}): JSX.Element {
  const all = logic.scanning.photos.value;
  return (
    <ol class="page-photos" aria-label={messages.value.pagePhotosLabel}>
      {photos.map((photo) => (
        <Photo key={photo.id} logic={logic} photo={photo} nth={all.findIndex(({ id }) => id === photo.id) + 1} />
      ))}
    </ol>
  );
}
