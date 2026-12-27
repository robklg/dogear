// A line or bars over the year. It draws what src/logic made: places and heights
// from 0 to 1, and texts. Labels are HTML placed by percentages, so they keep
// the text size of the browser. The picture has a name that says what it shows.
import type { ComponentChildren, JSX } from "preact";

/** The width of the drawing: a unit for each day of the year. Its height is 100. */
const WIDTH = 364;
const WEEK = 7;
const BAR = 5;

/** The place of a label, from 0 to 1, for app.css. */
const at = (x: number, y = 0): Readonly<Record<string, number>> => ({ "--x": x, "--y": y });

interface Month {
  readonly place: number;
  readonly name: string;
}

interface Mark {
  readonly place: number;
  readonly number: number;
  readonly showsNumber: boolean;
}

/** The names under the time axis, or nothing where another graph below shares them. */
function Months({ months }: { readonly months: readonly Month[] | null }): JSX.Element | null {
  return months === null ? null : (
    <div class="graph-axis graph-months" aria-hidden="true">
      {months.map(({ place, name }) => (
        <span key={place} style={at(place)}>
          {name}
        </span>
      ))}
    </div>
  );
}

interface PlotProps {
  readonly name: string;
  readonly top: string;
  readonly low?: boolean | undefined;
  readonly lines: ComponentChildren;
  readonly children?: ComponentChildren;
}

function Plot({ name, top, low, lines, children }: PlotProps): JSX.Element {
  return (
    <>
      <p class="graph-top" aria-hidden="true">
        {top}
      </p>
      <div class={low === true ? "graph-plot low" : "graph-plot"} role="img" aria-label={name}>
        <svg viewBox={`0 0 ${String(WIDTH)} 100`} preserveAspectRatio="none" aria-hidden="true" focusable="false">
          <line class="graph-base" x1="0" y1="100" x2={WIDTH} y2="100" />
          {lines}
        </svg>
        {children}
      </div>
    </>
  );
}

interface LineGraphProps {
  readonly name: string;
  readonly top: string;
  readonly points: readonly { readonly x: number; readonly y: number }[];
  readonly marks: readonly Mark[];
  /** A graph under another one, and lower than it. */
  readonly low?: boolean;
  /** Given to the lowest graph on a time axis, which names the months and the numbers of the marks. */
  readonly months: readonly Month[] | null;
}

export function LineGraph({ name, top, points, marks, low, months }: LineGraphProps): JSX.Element {
  const newest = points.at(-1);
  const lines = (
    <>
      {marks.map(({ place, number }) => (
        <line key={number} class="graph-mark" x1={place * WIDTH} y1="0" x2={place * WIDTH} y2="100" />
      ))}
      <polyline class="graph-line" points={points.flatMap(({ x, y }) => [x * WIDTH, y * 100]).join()} />
    </>
  );
  return (
    <div class="graph">
      <Plot name={name} top={top} low={low} lines={lines}>
        {newest === undefined ? null : (
          <span class="graph-point" style={at(newest.x, newest.y)} />
        )}
      </Plot>
      {months === null ? null : (
        <div class="graph-axis" aria-hidden="true">
          {marks.map(({ place, number, showsNumber }) =>
            showsNumber ? (
              <span key={number} class="graph-number" style={at(place)}>
                {number}
              </span>
            ) : null,
          )}
        </div>
      )}
      <Months months={months} />
    </div>
  );
}

interface BarGraphProps {
  readonly name: string;
  readonly top: string;
  /** The height of each week, the first week first. */
  readonly heights: readonly number[];
  readonly months: readonly Month[] | null;
}

export function BarGraph({ name, top, heights, months }: BarGraphProps): JSX.Element {
  const lines = heights.map((height, week) => (
    <rect
      // The weeks have their places.
      key={week}
      class={week === heights.length - 1 ? "graph-bar now" : "graph-bar"}
      x={week * WEEK + (WEEK - BAR) / 2}
      y={100 - height * 100}
      width={BAR}
      height={height * 100}
    />
  ));
  return (
    <div class="graph">
      <Plot name={name} top={top} low lines={lines} />
      <Months months={months} />
    </div>
  );
}
