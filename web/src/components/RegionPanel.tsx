import type { JSX, RefObject } from "preact";
import { useLayoutEffect, useRef } from "preact/hooks";

import { placedRegion, shareOfPoint, type Corner, type Region, type Selecting } from "../logic";
import { messages, type MessageKey } from "../messages";
import { Button } from "./ui/Button";

const CORNERS: readonly (readonly [Corner, MessageKey])[] = [
  ["topLeft", "cornerTopLeft"],
  ["topRight", "cornerTopRight"],
  ["bottomLeft", "cornerBottomLeft"],
  ["bottomRight", "cornerBottomRight"],
];

type Actions = Pick<Selecting, "moveCorner" | "nudge" | "turn" | "use" | "cancel">;

/** One corner of the frame, which a pointer drags and the arrow keys move. */
function Handle({
  corner,
  name,
  photo,
  selecting,
  isFirst,
}: {
  readonly corner: Corner;
  readonly name: string;
  readonly photo: RefObject<HTMLDivElement | null>;
  readonly selecting: Actions;
  /** The corner that takes the focus when the panel shows the selection. */
  readonly isFirst: boolean;
}): JSX.Element {
  const button = useRef<HTMLButtonElement | null>(null);
  useLayoutEffect(() => {
    if (isFirst) {
      button.current?.focus();
    }
  }, []);
  return (
    <button
      ref={button}
      type="button"
      class={`region-corner ${corner}`}
      aria-label={name}
      onPointerDown={(event) => {
        event.currentTarget.setPointerCapture(event.pointerId);
      }}
      onPointerMove={(event) => {
        if (event.currentTarget.hasPointerCapture(event.pointerId) && photo.current !== null) {
          selecting.moveCorner(corner, ...shareOfPoint(photo.current.getBoundingClientRect(), event.clientX, event.clientY));
        }
      }}
      onKeyDown={(event) => {
        if (selecting.nudge(corner, event.key)) {
          event.preventDefault();
        }
      }}
    />
  );
}

/** The whole photo with a frame around the part that the reader read. It is the content of a panel. */
export function RegionPanel({
  url,
  region,
  selecting,
}: {
  /** The address of the turned photo, empty while it is turned. */
  readonly url: string;
  readonly region: Region;
  readonly selecting: Actions;
}): JSX.Element {
  const text = messages.value;
  const photo = useRef<HTMLDivElement | null>(null);
  const placed = placedRegion(region);
  return (
    <>
      <p>{text.selectPartHint}</p>
      <div class="region-stage">
        <div ref={photo} class="region-photo">
          {url === "" ? null : <img src={url} alt="" draggable={false} />}
          <div class="region-shade" aria-hidden="true">
            <span style={placed} />
          </div>
          <div class="region-frame" style={placed}>
            {CORNERS.map(([corner, name], index) => (
              <Handle
                key={corner}
                corner={corner}
                name={text[name]}
                photo={photo}
                selecting={selecting}
                isFirst={index === 0}
              />
            ))}
          </div>
        </div>
      </div>
      <div class="page-actions compact">
        <Button press={selecting.turn}>{text.turnPhotoAction}</Button>
        <Button press={selecting.use}>{text.usePartAction}</Button>
        <Button press={selecting.cancel}>{text.cancelPartAction}</Button>
      </div>
    </>
  );
}
