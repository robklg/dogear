import type { ComponentChildren, JSX } from "preact";
import { useErrorBoundary } from "preact/hooks";

import { faultOf, reportFault } from "../logic";
import { messages } from "../messages";
import { Button } from "./ui/Button";
import { Alert } from "./ui/Notice";

interface ReloadProps {
  readonly reload: () => void;
}

export function ReloadButton({ reload }: ReloadProps): JSX.Element {
  return (
    <Button press={reload}>{messages.value.reloadAction}</Button>
  );
}

/** What the page shows in place of an app that cannot be rendered. */
function FaultScreen({ reload }: ReloadProps): JSX.Element {
  return (
    <main>
      <Alert message="faultDefect" />
      <ReloadButton reload={reload} />
    </main>
  );
}

interface FaultBoundaryProps extends ReloadProps {
  readonly children: ComponentChildren;
}

/**
 * The fault boundary of rendering. An error in a component is reported as a
 * fault, and the app gives way to the fault screen: what the components held
 * is not trusted after it, and a reload restores the state from the device.
 */
export function FaultBoundary({ children, reload }: FaultBoundaryProps): JSX.Element {
  const caught: readonly [unknown, () => void] = useErrorBoundary((error: unknown) => {
    reportFault(faultOf(error));
  });
  return caught[0] === undefined ? <>{children}</> : <FaultScreen reload={reload} />;
}
