import type { JSX } from "preact";
import { useLayoutEffect, useRef } from "preact/hooks";

import type { Logic, PagePhoto } from "../logic";
import { fill, messages } from "../messages";
import { Icon } from "./ui/Icon";
import { usePicture } from "./usePicture";

/** What the thumbnail shows of the photo: that it is read, what was read, or that it failed. */
function Tag({ photo }: { readonly photo: PagePhoto }): JSX.Element {
  if (photo.tag === null) {
    return <span class="spinner" />;
  }
  const { words, numbers } = photo;
  return (
    <span class="page-tag">
      {photo.mark === null ? null : <Icon name="again" />}
      {fill(messages.value[photo.tag], { words, numbers })}
    </span>
  );
}

/** What the thumbnail says, for a reader who does not see it. */
function nameOf(photo: PagePhoto): string {
  const text = messages.value;
  const state = fill(text[photo.message], { words: photo.words });
  const name = fill(text[photo.name], { number: photo.nth, numbers: photo.numbers, state });
  return photo.mark === null ? name : fill(text.photoNameMarked, { name, reason: text[photo.mark] });
}

function Thumbnail({ logic, photo }: { readonly logic: Logic; readonly photo: PagePhoto }): JSX.Element {
  const url = usePicture(photo.image);
  return (
    <li>
      <button
        type="button"
        class={photo.failed ? "page-thumb alert" : "page-thumb"}
        aria-label={nameOf(photo)}
        onClick={(event) => {
          // A tap does not focus a button on every phone, and the details give the focus back to it.
          event.currentTarget.focus();
          logic.scanning.open(photo.id);
        }}
      >
        <img src={url} alt="" />
        <Tag photo={photo} />
      </button>
    </li>
  );
}

/** The photos as a row of thumbnails, the newest in sight. */
export function PageStrip({ logic }: { readonly logic: Logic }): JSX.Element {
  const photos = logic.scanning.photos.value;
  const list = useRef<HTMLOListElement | null>(null);
  useLayoutEffect(() => {
    if (list.current !== null) {
      list.current.scrollLeft = list.current.scrollWidth;
    }
  }, [photos.length]);
  return (
    <ol ref={list} class="page-strip" aria-label={messages.value.pagePhotosLabel}>
      {photos.map((photo) => (
        <Thumbnail key={photo.id} logic={logic} photo={photo} />
      ))}
    </ol>
  );
}
