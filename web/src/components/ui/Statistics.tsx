import type { JSX } from "preact";

import { messages, type MessageKey } from "../../messages";

interface StatisticsProps {
  /** Each as a person reads it, in the order in which they show. */
  readonly statistics: readonly { readonly key: string; readonly value: string; readonly name: MessageKey }[];
}

/** Any statistics, each a number with its name. */
export function Statistics({ statistics }: StatisticsProps): JSX.Element {
  return (
    <dl class="statistics">
      {statistics.map(({ key, value, name }) => (
        <div key={key}>
          <dt>{messages.value[name]}</dt>
          <dd>{value}</dd>
        </div>
      ))}
    </dl>
  );
}
