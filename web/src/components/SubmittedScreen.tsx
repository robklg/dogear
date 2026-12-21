import type { JSX } from "preact";

import type { Logic } from "../logic";
import { messages } from "../messages";
import { ReadFor, SessionBook } from "./SessionBook";
import { Score } from "./ui/Score";
import { ScreenFrame } from "./ui/ScreenFrame";

function Summary({ logic }: { readonly logic: Logic }): JSX.Element | null {
  const summary = logic.view.summary.value;
  return summary === "" ? null : (
    <div>
      <p class="hint">{messages.value.yourSummary}</p>
      <blockquote>{summary}</blockquote>
    </div>
  );
}

export function SubmittedScreen({ logic }: { readonly logic: Logic }): JSX.Element {
  const text = messages.value;
  return (
    <ScreenFrame title={text.submittedTitle} primary={{ label: text.doneAction, act: logic.view.showBooks }}>
      <Score message={logic.assessment.notice.value} score={logic.assessment.score.value} />
      <div>
        <SessionBook logic={logic} />
        <ReadFor logic={logic} />
      </div>
      {logic.view.summarySaved.value ? <p>{text.summarySaved}</p> : null}
      <Summary logic={logic} />
    </ScreenFrame>
  );
}
