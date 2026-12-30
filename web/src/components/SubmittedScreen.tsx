import type { JSX } from "preact";

import type { Logic } from "../logic";
import { fill, messages } from "../messages";
import { ChallengeNote } from "./ChallengeNote";
import { Findings } from "./Findings";
import { FinishBook, FinishedNote } from "./FinishBook";
import { PagePhotos } from "./PagePhotos";
import { ReadingTime } from "./ReadingTime";
import { ReadFor, SessionBook } from "./SessionBook";
import { Button } from "./ui/Button";
import { EndActions } from "./ui/EndActions";
import { Status } from "./ui/Notice";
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

/** The words of the reading session, and how far the reader is in the book. */
function Read({ logic }: { readonly logic: Logic }): JSX.Element {
  const text = messages.value;
  const lines = [logic.progress.words.value, logic.progress.pages.value].flatMap((line) => line ?? []);
  return (
    <div>
      {lines.map(({ message, values }) => (
        <p key={message}>{fill(text[message], values)}</p>
      ))}
    </div>
  );
}

/** The photos that the core server gave no pages for, so that none is lost without a word. */
function Unread({ logic }: { readonly logic: Logic }): JSX.Element | null {
  const failed = logic.scanning.photos.value.filter((photo) => photo.failed);
  return failed.length === 0 ? null : <PagePhotos logic={logic} photos={failed} />;
}

/** The streak, once the day of this reading session counts for it. */
function Streak({ logic }: { readonly logic: Logic }): JSX.Element | null {
  const line = logic.balance.streakOfSession.value;
  return line === null ? null : <p class="hint">{fill(messages.value[line.message], line.values)}</p>;
}

/** The questions on what was read: that they are made, and the way to answer them. */
function Questions({ logic }: { readonly logic: Logic }): JSX.Element {
  const text = messages.value;
  const notice = logic.quiz.notice.value;
  return (
    <div>
      <Status message={notice} />
      {notice === "questionsSlow" ? <Button press={logic.quiz.lookAgain}>{text.lookAgainAction}</Button> : null}
      {logic.quiz.state.value === "open" ? (
        <Button press={logic.view.showQuestions}>{text.answerQuestionsAction}</Button>
      ) : null}
    </div>
  );
}

/** Of a finished book: the way to its celebration. */
function Finished({ logic, bookId }: { readonly logic: Logic; readonly bookId: string | null }): JSX.Element | null {
  return bookId !== null && logic.finishedBooks.isFinished(bookId) ? (
    <FinishedNote open={logic.celebration.open} />
  ) : null;
}

/** The way back to a skipped summary, while the reader can still write it. */
function toSummaryOf(logic: Logic): (() => void) | undefined {
  const shown = logic.reading.session.value;
  return shown.kind === "submitted" && logic.view.canWriteSummary.value
    ? () => {
        logic.view.writeSummary(shown.id);
      }
    : undefined;
}

/** Until when a skipped summary can still be written, so a reader knows what an answer ends. */
function StillOpen({ logic }: { readonly logic: Logic }): JSX.Element | null {
  const stillOpen = logic.view.summaryStillOpen.value;
  return stillOpen === null ? null : <p class="hint">{messages.value[stillOpen]}</p>;
}

export function SubmittedScreen({ logic }: { readonly logic: Logic }): JSX.Element {
  const text = messages.value;
  const bookId = logic.view.bookId.value;
  return (
    <ScreenFrame
      title={text.submittedTitle}
      back={toSummaryOf(logic)}
      primary={{ label: text.doneAction, act: logic.view.showBooks }}
    >
      <StillOpen logic={logic} />
      <Score score={logic.quiz.score.value} />
      <Streak logic={logic} />
      <ChallengeNote line={logic.challenge.submittedLine.value} />
      <Questions logic={logic} />
      <div>
        <SessionBook logic={logic} />
        <ReadFor logic={logic} />
        <ReadingTime logic={logic} time={logic.view.time.value} />
      </div>
      <Read logic={logic} />
      <Unread logic={logic} />
      {logic.view.summarySaved.value ? <p>{text.summarySaved}</p> : null}
      {logic.view.readingSaved.value ? <p>{text.readingSaved}</p> : null}
      <Summary logic={logic} />
      <Findings findings={logic.quiz.findings.value} />
      <Finished logic={logic} bookId={bookId} />
      <EndActions>{bookId === null ? null : <FinishBook logic={logic} bookId={bookId} />}</EndActions>
    </ScreenFrame>
  );
}
