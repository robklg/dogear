import type { JSX } from "preact";

import type { Logic } from "../logic";
import { messages } from "../messages";
import { Status } from "./Feedback";
import { ScreenFrame } from "./ScreenFrame";

export function CheckingScreen({ logic }: { readonly logic: Logic }): JSX.Element {
  return (
    <ScreenFrame title={messages.value.checkingTitle}>
      <Status message={logic.view.checkingNotice.value} />
    </ScreenFrame>
  );
}
