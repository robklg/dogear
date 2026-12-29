// One reading session of a reader, as a parent reads it (SCREEN-105). Nothing on it can be changed: the options of a
// question are text, and Back is the only control.
import type { JSX } from "preact";

import type { Logic, ShownReaderSession, ShownSessionOption, ShownSessionQuestion, ShownSessionWord } from "../logic";
import { fill, messages } from "../messages";
import { Findings } from "./Findings";
import { HouseholdNotice } from "./HouseholdScreen";
import { GeneralNote, Meaning, Source } from "./QuizScreen";
import { Cover } from "./ui/Cover";
import { Status } from "./ui/Notice";
import { Score } from "./ui/Score";
import { ScreenFrame } from "./ui/ScreenFrame";
import { Statistics } from "./ui/Statistics";

/** The level of the headings of the parts: one lower where a page holds several screens, as the gallery does. */
type Level = 2 | 3;
type Heading = "h2" | "h3";

interface PartProps {
  readonly shown: ShownReaderSession;
  readonly heading: Heading;
}

/** The book, when it was read, for how long, and what that earned. */
function Read({ shown }: { readonly shown: ShownReaderSession }): JSX.Element {
  const { book, day, start, time, score } = shown;
  return (
    <>
      <div class="part session-book">
        <Cover url={book.cover} title={book.title} />
        <div>
          <p class="about">{book.title}</p>
          {book.author === null ? null : <p class="author">{book.author}</p>}
        </div>
      </div>
      <div class="part">
        <p>{day}</p>
        <p class="hint">{start}</p>
        <Statistics statistics={time} />
      </div>
      <Score score={score} />
    </>
  );
}

function Summary({ shown, heading: Heading }: PartProps): JSX.Element {
  const text = messages.value;
  return (
    <>
      <section class="part">
        <Heading class="part-title">{text.readerSummaryTitle}</Heading>
        {shown.summary === null ? <p>{text.readerSummaryNone}</p> : <blockquote>{shown.summary}</blockquote>}
        {shown.findingsAwaited ? <p class="hint">{text.readerFindingsAwaited}</p> : null}
      </section>
      <Findings findings={shown.findings} heading={Heading} titleKey="readerFindingsTitle" />
    </>
  );
}

/** An option as text, with a tag where it is the right one and one where the reader chose it. */
function Option({ option }: { readonly option: ShownSessionOption }): JSX.Element {
  const text = messages.value;
  return (
    <li>
      <span>{option.text}</span>
      {option.right ? <span class="hint">{text.rightAnswerTag}</span> : null}
      {option.chosen ? <span class="hint">{text.readerAnswerTag}</span> : null}
    </li>
  );
}

interface AskedProps {
  readonly question: ShownSessionQuestion;
  readonly heading: "h3" | "h4";
}

/**
 * A question with its options and the answer. As for the reader, the sentence of a question about a word stands above
 * the options, and that of another one below them.
 */
function Asked({ question, heading: Heading }: AskedProps): JSX.Element {
  const text = messages.value;
  const { number, count, hint, options, result, aboutWord } = question;
  const ofWord = aboutWord !== undefined;
  return (
    <div class="asked">
      <p class="hint">{fill(text.questionNumber, { number, count })}</p>
      <Heading>{question.text}</Heading>
      {hint === null ? null : <p class="hint">{fill(text[hint.message], hint.values)}</p>}
      {ofWord ? <Source question={question} /> : null}
      <ul class="read-options">
        {options.map((option, place) => (
          <Option key={place} option={option} />
        ))}
      </ul>
      <p>{fill(text[result.message], result.values)}</p>
      <Meaning about={aboutWord} note="readerGeneralMeaning" />
      {ofWord ? null : <Source question={question} />}
    </div>
  );
}

function Questions({ shown, heading: Heading }: PartProps): JSX.Element {
  const text = messages.value;
  return (
    <section class="part">
      <Heading class="part-title">{text.questionsTitle}</Heading>
      {shown.noQuestions === null ? null : <p>{text[shown.noQuestions]}</p>}
      {shown.questions.map((question) => (
        <Asked key={question.id} question={question} heading={Heading === "h2" ? "h3" : "h4"} />
      ))}
    </section>
  );
}

function Word({ word }: { readonly word: ShownSessionWord }): JSX.Element {
  const { text: named, language, explanation, isGeneral, unexplained } = word;
  return (
    <li>
      <dl class="meaning">
        <dt lang={language}>{named}</dt>
        {explanation === null ? null : <dd>{explanation}</dd>}
        {unexplained === null ? null : <dd class="hint">{messages.value[unexplained]}</dd>}
      </dl>
      <GeneralNote isGeneral={isGeneral} message="readerGeneralMeaning" />
    </li>
  );
}

/** The unknown words, or nothing where the reader was not asked for words. */
function Words({ shown, heading: Heading }: PartProps): JSX.Element | null {
  const { words } = shown;
  const text = messages.value;
  return words === null ? null : (
    <section class="part">
      <Heading class="part-title">{text.readerWordsTitle}</Heading>
      {words.length === 0 ? <p>{text.readerWordsNone}</p> : null}
      <ul class="read-words">
        {words.map((word) => (
          <Word key={word.id} word={word} />
        ))}
      </ul>
    </section>
  );
}

interface ReadingSessionProps {
  readonly shown: ShownReaderSession;
  readonly level?: Level;
}

/** A reading session of a reader. It takes shown data, so the gallery draws it without a core server. */
export function ReaderSessionParts({ shown, level = 2 }: ReadingSessionProps): JSX.Element {
  const heading: Heading = level === 2 ? "h2" : "h3";
  return (
    <>
      <Read shown={shown} />
      <Summary shown={shown} heading={heading} />
      <Questions shown={shown} heading={heading} />
      <Words shown={shown} heading={heading} />
    </>
  );
}

/** The reading session, or what to say in its place. */
function OfSession({ logic }: { readonly logic: Logic }): JSX.Element {
  const { readerSession } = logic;
  const shown = readerSession.shown.value;
  return (
    <>
      <Status message={readerSession.notice.value} />
      {shown === null ? null : <ReaderSessionParts shown={shown} />}
    </>
  );
}

/** The screen of one reading session of the chosen reader. */
export function ReaderSessionScreen({ logic }: { readonly logic: Logic }): JSX.Element {
  const { household, navigation } = logic;
  const text = messages.value;
  const reader = household.reader.value;
  return (
    <ScreenFrame
      title={reader === null ? text.roleReader : fill(text.readerSessionTitle, { name: reader.name })}
      back={navigation.back}
    >
      <HouseholdNotice household={household} />
      {reader === null ? null : <OfSession logic={logic} />}
    </ScreenFrame>
  );
}
