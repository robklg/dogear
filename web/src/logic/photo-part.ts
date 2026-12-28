// A region of a photo: where its corners can go, and how it turns with its photo.
import type { PhotoPart, Quarters, Region } from "./ports";

export type Corner = "topLeft" | "topRight" | "bottomLeft" | "bottomRight";

export const WHOLE: Region = { left: 0, top: 0, width: 1, height: 1 };

/** A side of a region is at least this share of the photo. */
export const SMALLEST_SIDE = 0.1;

// The shares are kept to four places, so that sums of them compare as they read.
function share(value: number): number {
  return Math.round(value * 10_000) / 10_000;
}

function within(value: number, least: number, most: number): number {
  return Math.min(Math.max(value, least), most);
}

/** The two ends of a side after the one at its start or its end was moved. */
function side(start: number, length: number, isStart: boolean, to: number): { readonly start: number; readonly length: number } {
  const end = start + length;
  const from = isStart ? within(to, 0, end - SMALLEST_SIDE) : start;
  const until = isStart ? end : within(to, start + SMALLEST_SIDE, 1);
  return { start: share(from), length: share(until - from) };
}

/** The region after a corner was moved to a point, as shares of the photo. */
export function movedCorner(region: Region, corner: Corner, x: number, y: number): Region {
  const across = side(region.left, region.width, corner === "topLeft" || corner === "bottomLeft", x);
  const down = side(region.top, region.height, corner === "topLeft" || corner === "topRight", y);
  return { left: across.start, top: down.start, width: across.length, height: down.length };
}

function turnedOnce({ left, top, width, height }: Region): Region {
  return { left: share(1 - top - height), top: left, width: height, height: width };
}

/** The same part of the picture after it was turned by quarters. */
export function turnedRegion(region: Region, quarters: Quarters): Region {
  return quarters === 0 ? region : turnedRegion(turnedOnce(region), (quarters - 1) as Quarters);
}

export function isWholeRegion({ left, top, width, height }: Region): boolean {
  return left === 0 && top === 0 && width === 1 && height === 1;
}

export function isSamePart(one: PhotoPart, other: PhotoPart): boolean {
  return (
    one.quarters === other.quarters &&
    one.region.left === other.region.left &&
    one.region.top === other.region.top &&
    one.region.width === other.region.width &&
    one.region.height === other.region.height
  );
}

/** How far an arrow key moves a corner, as a share of the photo. */
const STEP = 0.02;

const ARROWS: Readonly<Record<string, readonly [number, number]>> = {
  ArrowLeft: [-STEP, 0],
  ArrowRight: [STEP, 0],
  ArrowUp: [0, -STEP],
  ArrowDown: [0, STEP],
};

/** The point to which a key moves a corner, or null for a key that moves none. */
export function nudgedPoint(region: Region, corner: Corner, key: string): readonly [number, number] | null {
  const by = ARROWS[key];
  if (by === undefined) {
    return null;
  }
  const x = corner === "topLeft" || corner === "bottomLeft" ? region.left : region.left + region.width;
  const y = corner === "topLeft" || corner === "topRight" ? region.top : region.top + region.height;
  return [x + by[0], y + by[1]];
}

interface Box {
  readonly left: number;
  readonly top: number;
  readonly width: number;
  readonly height: number;
}

function percent(value: number): string {
  return `${String(value * 100)}%`;
}

/** Where the region lies on the box of its photo, as percentages of it. */
export function placedRegion({ left, top, width, height }: Region): Readonly<Record<keyof Region, string>> {
  return { left: percent(left), top: percent(top), width: percent(width), height: percent(height) };
}

/** A point of the window as shares of the box of the photo on the screen. */
export function shareOfPoint(box: Box, x: number, y: number): readonly [number, number] {
  return [(x - box.left) / box.width, (y - box.top) / box.height];
}

export function addedQuarters(one: Quarters, other: Quarters): Quarters {
  return ((one + other) % 4) as Quarters;
}
