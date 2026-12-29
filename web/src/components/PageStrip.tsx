import type { JSX } from "preact";
import { useLayoutEffect, useRef } from "preact/hooks";

import type { Gap, Logic, PagePhoto } from "../logic";
import { fill, messages, sayOf } from "../messages";
import { BeingRead } from "./ui/BeingRead";
import { Icon } from "./ui/Icon";
import { usePicture } from "./usePicture";

/** What the thumbnail shows of the photo: that it is being read, what was read, or that it failed. */
function Tag({ photo }: { readonly photo: PagePhoto }): JSX.Element {
  if (photo.tag === null) {
    return <BeingRead label={messages.value.readingTag} />;
  }
  const { words, tagNumbers } = photo;
  return (
    <span class="page-tag">
      {photo.mark === null ? null : <Icon name="again" />}
      {fill(messages.value[photo.tag], { words, numbers: tagNumbers })}
      {photo.isProvisional ? <span class="dots" /> : null}
    </span>
  );
}

/** What the thumbnail says, for a reader who does not see it. */
function nameOf(photo: PagePhoto): string {
  const text = messages.value;
  const state = fill(text[photo.message], { words: photo.words });
  const name = fill(text[photo.name], { number: photo.nth, numbers: photo.numbers, state });
  const said = [...photo.notes.map(sayOf), ...(photo.isProvisional ? [text.photoProvisional] : [])];
  return said.reduce((all, reason) => fill(text.photoNameMarked, { name: all, reason }), name);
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
        {photo.image === null ? null : <img src={url} alt="" />}
        <Tag photo={photo} />
      </button>
    </li>
  );
}

/** A place where pages are missing, drawn as no photo is. */
function GapThumbnail({ logic, gap }: { readonly logic: Logic; readonly gap: Gap }): JSX.Element {
  return (
    <li>
      <button
        type="button"
        class="page-thumb gap"
        aria-label={sayOf(gap.note)}
        onClick={(event) => {
          event.currentTarget.focus();
          logic.scanning.open(gap.id);
        }}
      >
        <span class="gap-mark">{messages.value.missingMark}</span>
        {gap.label === "" ? null : <span class="page-tag">{gap.label}</span>}
      </button>
    </li>
  );
}

/** The photos as a row of thumbnails, the newest in sight, with the places where pages are missing. */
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
      {logic.scanning.strip.value.map((item) =>
        item.kind === "gap" ? (
          <GapThumbnail key={item.gap.id} logic={logic} gap={item.gap} />
        ) : (
          // The thumbnail stays the same element when a region or a turned photo takes the place of its photo.
          <Thumbnail key={item.photo.thumbnailId} logic={logic} photo={item.photo} />
        ),
      )}
    </ol>
  );
}
