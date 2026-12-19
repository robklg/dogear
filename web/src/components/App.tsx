import type { JSX } from "preact";

import { serverStateMessage, type ServerStatus } from "../logic/server-status";
import { messages } from "../messages";

export function App({ status }: { readonly status: ServerStatus }): JSX.Element {
  const text = messages.value;
  return (
    <main>
      <h1>{text.appName}</h1>
      <p role="status">{text[serverStateMessage[status.state.value]]}</p>
    </main>
  );
}
