import type { JSX } from "preact";

import type { Logic, ShownOption, ShownQuestion } from "../logic";
import { fill, messages, type MessageKey } from "../messages";
import { Findings } from "./Findings";
import { Button } from "./ui/Button";
import { Status } from "./ui/Notice";
import { Score } from "./ui/Score";
import { ScreenFrame } from "./ui/ScreenFrame";

const tags: Readonly<Record<ShownOption["mark"], MessageKey | null>> = {
  none: null,
  right: "rightAnswerTag",
  chosen: "yourAnswerTag",
};

interface OptionsProps {
  readonly question: ShownQuestion;
  readonly choose: (option: number) => void;
}

/** The options of a question. After the answer they stay, and say which one is right. */
function Options({ question, choose }: OptionsProps): JSX.Element {
  const text = messages.value;
  return (
    <div class="options">
      {question.options.map((option, place) => {
        const tag = tags[option.mark];
        return (
          <Button
            key={place}
            unavailable={question.result !== null}
            press={() => {
              choose(place);
            }}
          >
            {option.text}
            {tag === null ? null : <span class="hint">{text[tag]}</span>}
          </Button>
        );
      })}
    </div>
  );
}

/** The sentence of the book, under what introduces it, where the question has one. */
export function Source({
  question,
}: {
  readonly question: Pick<ShownQuestion, "source" | "quote" | "aboutWord">;
}): JSX.Element | null {
  const { source, quote, aboutWord } = question;
  if (source === null) {
    return null;
  }
  return (
    <div>
      <p class="hint">{fill(messages.value[source.message], source.values)}</p>
      <blockquote lang={aboutWord?.language ?? undefined}>{quote}</blockquote>
    </div>
  );
}

interface MeaningProps {
  readonly about: ShownQuestion["aboutWord"];
  /** What is said below a general explanation. */
  readonly note?: MessageKey | undefined;
}

/** After the answer of a word question: what the word means there. */
export function Meaning({ about, note }: MeaningProps): JSX.Element | null {
  if (!about?.meaning) {
    return null;
  }
  return (
    <>
      {/* The explanation is a whole text, so no text of the app introduces it. */}
      <dl class="meaning">
        <dt lang={about.language ?? undefined}>{about.meaning.word}</dt>
        <dd>{about.meaning.explanation}</dd>
      </dl>
      <GeneralNote isGeneral={about.meaning.isGeneral} message={note} />
    </>
  );
}

/** Below an explanation without a sentence of the book: that it tells the general meaning (SCREEN-095). */
export function GeneralNote({
  isGeneral,
  message = "generalMeaning",
}: {
  readonly isGeneral: boolean;
  readonly message?: MessageKey | undefined;
}): JSX.Element | null {
  return isGeneral ? <p class="hint">{messages.value[message]}</p> : null;
}

function Hint({ question }: { readonly question: ShownQuestion }): JSX.Element | null {
  const { hint, hintValues = {} } = question;
  return hint === null ? null : <p class="hint">{fill(messages.value[hint], hintValues)}</p>;
}

/** A word is asked in its sentence, so that sentence stands above the options, also before the answer. */
function SentenceAbove({ question }: { readonly question: ShownQuestion }): JSX.Element | null {
  return question.aboutWord === undefined ? null : <Source question={question} />;
}

/** The sentence that gives the answer of another question comes after it. */
function SentenceBelow({ question }: { readonly question: ShownQuestion }): JSX.Element | null {
  return question.aboutWord !== undefined || question.result === null ? null : <Source question={question} />;
}

/** Whether the chosen option is the right one, in a region that is there before the answer. */
function Result({ question }: { readonly question: ShownQuestion }): JSX.Element {
  const { message, values = {} } = question.result ?? { message: null };
  return <Status message={message} values={values} />;
}

interface AskedProps extends OptionsProps {
  /** The level of the heading that holds the question. */
  readonly heading?: "h2" | "h3";
}

/**
 * One question with its options, and after the answer what the book says. A word question asks what a word means in
 * its sentence, so that sentence stands above the options, and the explanation comes after the answer (SCREEN-073).
 * A word that the app found on no page has no sentence, and its explanation says so (SCREEN-095).
 */
export function Asked({ question, choose, heading: Heading = "h2" }: AskedProps): JSX.Element {
  const text = messages.value;
  return (
    <>
      <p class="hint">{fill(text.questionNumber, { number: question.number, count: question.count })}</p>
      <Heading>{question.text}</Heading>
      <Hint question={question} />
      <SentenceAbove question={question} />
      <Options question={question} choose={choose} />
      <Result question={question} />
      <Meaning about={question.aboutWord} />
      <SentenceBelow question={question} />
    </>
  );
}

/** Without a question to show: that they are answered, or what the app waits for. */
function Over({ logic }: { readonly logic: Logic }): JSX.Element {
  const { quiz } = logic;
  return (
    <>
      {quiz.state.value === "answered" ? <p>{messages.value.questionsDone}</p> : null}
      <Status message={quiz.notice.value} />
      <Score score={quiz.score.value} />
      <Findings findings={quiz.findings.value} />
    </>
  );
}

/** The primary action: none before the answer, then on to the next question, and at the end Done. */
function onwardOf(logic: Logic, question: ShownQuestion | null): { label: string; act: () => void } | undefined {
  const text = messages.value;
  if (question === null) {
    return { label: text.doneAction, act: logic.navigation.back };
  }
  return question.result === null ? undefined : { label: text.nextQuestionAction, act: logic.quiz.next };
}

/** The questions on a reading session, one at a time. */
export function QuizScreen({ logic }: { readonly logic: Logic }): JSX.Element {
  const question = logic.quiz.question.value;
  return (
    // Each question is a screen of its own, so the focus moves to the top of it.
    <ScreenFrame
      key={question?.number ?? ""}
      title={messages.value.questionsTitle}
      back={logic.navigation.back}
      primary={onwardOf(logic, question)}
    >
      {question === null ? <Over logic={logic} /> : <Asked question={question} choose={logic.quiz.choose} />}
    </ScreenFrame>
  );
}
