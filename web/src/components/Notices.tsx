import type { JSX } from "preact";
import { useId } from "preact/hooks";

import {
  rejectionKey,
  rejectionMessage,
  type FaultNotices,
  type Logic,
  type Reading,
  type Rejection,
} from "../logic";
import { messages } from "../messages";
import { ReloadButton } from "./FaultBoundary";
import { Status } from "./Feedback";
import { focusScreenHeading } from "./ScreenFrame";

interface RejectionNoticeProps {
  readonly rejection: Rejection;
  readonly reading: Reading;
}

function RejectionNotice({ rejection, reading }: RejectionNoticeProps): JSX.Element {
  const text = messages.value;
  const message = useId();
  return (
    <li>
      <p id={message} role="alert">
        {text[rejectionMessage[rejection.code]]}
      </p>
      <button
        type="button"
        aria-describedby={message}
        onClick={() => {
          reading.dismissRejection(rejection);
          // The button leaves the page, and the focus would fall to the body.
          focusScreenHeading();
        }}
      >
        {text.dismissAction}
      </button>
    </li>
  );
}

function Rejections({ reading }: { readonly reading: Reading }): JSX.Element | null {
  const rejections = reading.rejections.value;
  if (rejections.length === 0) {
    return null;
  }
  return (
    <ul class="rejections">
      {rejections.map((rejection) => (
        <RejectionNotice key={rejectionKey(rejection)} rejection={rejection} reading={reading} />
      ))}
    </ul>
  );
}

// One live region that stays in the page, so that assistive technology
// announces a fault when its text appears.
function Faults({ faults }: { readonly faults: FaultNotices }): JSX.Element {
  const text = messages.value;
  return (
    <>
      <div role="alert">
        {faults.messages.value.map((message) => (
          <p key={message}>{text[message]}</p>
        ))}
      </div>
      {faults.reloadAdvised.value ? <ReloadButton reload={faults.reload} /> : null}
    </>
  );
}

/**
 * What became of the reading sessions on the device: that writes wait, which
 * were rejected, and the assessment of the submitted one. `App` renders it
 * once, outside the screen, so a change of screen tells nothing again.
 */
export function Notices({ logic }: { readonly logic: Logic }): JSX.Element {
  return (
    <section class="notices" aria-label={messages.value.noticesLabel}>
      <Faults faults={logic.faults} />
      <Status message={logic.view.unsentNotice.value} />
      <Status message={logic.assessment.notice.value} values={{ score: logic.assessment.score.value }} />
      <Rejections reading={logic.reading} />
    </section>
  );
}
