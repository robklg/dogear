import type { JSX } from "preact";

import type { ShownFinding } from "../logic";
import { fill, messages, type MessageKey } from "../messages";

interface FindingsProps {
  readonly findings: readonly ShownFinding[];
  /** The level of its heading, which follows from what stands above it. */
  readonly heading?: "h2" | "h3";
  /** What its heading says. */
  readonly titleKey?: MessageKey;
}

/** What the summary got wrong or left out, each with the sentence of the book. Nothing without one. */
export function Findings({
  findings,
  heading: Heading = "h2",
  titleKey = "findingsTitle",
}: FindingsProps): JSX.Element | null {
  const text = messages.value;
  return findings.length === 0 ? null : (
    <section class="findings">
      <Heading>{text[titleKey]}</Heading>
      {findings.map((finding, place) => (
        <div key={place}>
          {finding.heading === null ? null : <p>{text[finding.heading]}</p>}
          <p>{finding.text}</p>
          <p class="hint">{fill(text[finding.source.message], finding.source.values)}</p>
          <blockquote>{finding.quote}</blockquote>
        </div>
      ))}
    </section>
  );
}
