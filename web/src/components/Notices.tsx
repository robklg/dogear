import type { JSX } from "preact";

import {
  rejectionMessage,
  type FaultNotices,
  type Logic,
  type Reading,
  type Rejection,
} from "../logic";
import { messages, type MessageKey } from "../messages";
import { ReloadButton } from "./FaultBoundary";
import { Button } from "./ui/Button";
import { AlertToDismiss, Status } from "./ui/Notice";
import { focusScreenHeading } from "./ui/ScreenFrame";

interface RejectionNoticeProps {
  readonly rejection: Rejection;
  readonly reading: Reading;
}

function RejectionNotice({ rejection, reading }: RejectionNoticeProps): JSX.Element {
  return (
    <li>
      <AlertToDismiss
        message={rejectionMessage[rejection.code]}
        dismiss={() => {
          reading.dismissRejection(rejection);
          // The button leaves the page, and the focus would fall to the body.
          focusScreenHeading();
        }}
      />
    </li>
  );
}

function Rejections({ reading }: { readonly reading: Reading }): JSX.Element | null {
  const rejections = reading.rejections.value;
  if (rejections.length === 0) {
    return null;
  }
  return (
    <ul>
      {rejections.map((rejection) => (
        <RejectionNotice key={rejection.key} rejection={rejection} reading={reading} />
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
      <div role="alert" class="notice alert">
        {faults.messages.value.map((message) => (
          <p key={message}>{text[message]}</p>
        ))}
      </div>
      {faults.reloadAdvised.value ? <ReloadButton reload={faults.reload} /> : null}
    </>
  );
}

// The submitted screen tells the assessment in its own region, as the score.
function assessmentNotice(logic: Logic): MessageKey | null {
  return logic.view.screen.value === "submitted" ? null : logic.assessment.notice.value;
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
      <Status message={logic.view.unreadNotice.value} />
      <Status message={logic.view.summaryRoomNotice.value} />
      {logic.view.offersSendNow.value ? (
        <Button
          variant="text"
          press={() => {
            void logic.wake();
            // The button leaves the page, and the focus would fall to the body.
            focusScreenHeading();
          }}
        >
          {messages.value.sendNowAction}
        </Button>
      ) : null}
      <Status message={logic.reading.endedNotice.value} />
      <Status message={logic.books.added.value} />
      <Status message={logic.progress.notice.value} />
      <Status message={assessmentNotice(logic)} values={{ score: logic.assessment.score.value }} />
      <Rejections reading={logic.reading} />
    </section>
  );
}
