import type { JSX } from "preact";

import type { ChallengeChoice, ChallengeView, Line, Logic } from "../logic";
import { fill, messages, type MessageKey } from "../messages";
import { Asked } from "./QuizScreen";
import { Button } from "./ui/Button";
import { Alert, Status } from "./ui/Notice";
import { ScreenFrame, type PrimaryAction } from "./ui/ScreenFrame";
import { Statistics } from "./ui/Statistics";

type Kind = ChallengeView["kind"];
type Of<Name extends Kind> = Extract<ChallengeView, { readonly kind: Name }>;

/** What a person can do on the screen. */
export interface ChallengeActions {
  readonly back: () => void;
  readonly answer: (choice: ChallengeChoice) => void;
  readonly answerQuestion: (option: number) => void;
  readonly next: () => void;
  /** Go on to where the challenge is done: the book, or with null the books. */
  readonly goTo: (bookId: string | null) => void;
}

interface FrameProps {
  readonly view: ChallengeView;
  readonly sending: boolean;
  readonly notSaved: boolean;
  readonly actions: ChallengeActions;
  /** The level of the headings under the title. */
  readonly heading?: "h2" | "h3";
}

interface BodyProps<Name extends Kind> extends Omit<FrameProps, "view"> {
  readonly view: Of<Name>;
}

const titles: Readonly<Record<Kind, MessageKey>> = {
  awaited: "challengeTitle",
  unreachable: "challengeTitle",
  none: "challengeTitle",
  offered: "challengeLineOffered",
  running: "challengeLineRunning",
  question: "challengeLineRunning",
  checked: "challengeLineRunning",
  met: "challengeLineMet",
};

function Told({ line, hint }: { readonly line: Line | null; readonly hint?: boolean }): JSX.Element | null {
  return line === null ? null : (
    <p class={hint === true ? "hint" : undefined}>{fill(messages.value[line.message], line.values)}</p>
  );
}

function Rule({ rule }: { readonly rule: MessageKey | null }): JSX.Element | null {
  return rule === null ? null : <p class="hint">{messages.value[rule]}</p>;
}

interface UsualProps extends Pick<FrameProps, "heading"> {
  readonly usual: Of<"offered">["usual"];
}

function Usual({ usual, heading: Heading = "h2" }: UsualProps): JSX.Element | null {
  return usual === null ? null : (
    <section>
      <Heading>{messages.value[usual.heading]}</Heading>
      <Statistics statistics={usual.statistics} />
    </section>
  );
}

function Offered({ view, sending, actions, heading }: BodyProps<"offered">): JSX.Element {
  const text = messages.value;
  return (
    <>
      <Told line={view.task} />
      <Rule rule={view.rule} />
      <Usual usual={view.usual} heading={heading ?? "h2"} />
      <div>
        <Told line={view.earns} />
        <Told line={view.until} />
        <p class="hint">{text.challengeCostsNothing}</p>
      </div>
      {view.canPostpone ? (
        <Button
          waiting={sending}
          press={() => {
            actions.answer("postponed");
          }}
        >
          {text.challengePostponeAction}
        </Button>
      ) : null}
      <Button
        variant="text"
        waiting={sending}
        press={() => {
          actions.answer("skipped");
        }}
      >
        {text.challengeSkipAction}
      </Button>
    </>
  );
}

function Running({ view }: BodyProps<"running">): JSX.Element {
  return (
    <>
      <Told line={view.task} />
      <Rule rule={view.rule} />
      <div>
        <Told line={view.progress} />
        <Told line={view.until} hint />
      </div>
    </>
  );
}

/** How a challenge ended: what it earned where it is met, and how a check went. */
function Ending({ view }: { readonly view: Of<"checked" | "met"> }): JSX.Element {
  return (
    <>
      <Told line={view.kind === "met" ? view.earned : null} />
      <Told line={view.result} />
    </>
  );
}

/** That there is no challenge, or why the screen does not know yet. */
function Absent({ kind }: { readonly kind: "awaited" | "unreachable" | "none" }): JSX.Element | null {
  if (kind === "unreachable") {
    return <Status message="serverUnreachable" />;
  }
  return kind === "none" ? <p>{messages.value.challengeNone}</p> : null;
}

interface RestProps extends Pick<FrameProps, "actions" | "heading"> {
  readonly view: Exclude<ChallengeView, Of<"offered" | "running">>;
}

/** A question of a check, or a screen without anything to do. */
function Rest({ view, actions, heading = "h2" }: RestProps): JSX.Element {
  if (view.kind === "question") {
    return <Asked question={view.question} choose={actions.answerQuestion} heading={heading} />;
  }
  return "result" in view ? <Ending view={view} /> : <Absent kind={view.kind} />;
}

function Body(props: FrameProps): JSX.Element {
  const { view } = props;
  if (view.kind === "offered") {
    return <Offered {...props} view={view} />;
  }
  return view.kind === "running" ? <Running {...props} view={view} /> : <Rest {...props} view={view} />;
}

function toBooks(actions: ChallengeActions): PrimaryAction {
  return {
    label: messages.value.challengeToBooksAction,
    act: () => {
      actions.goTo(null);
    },
  };
}

function accept({ sending, actions }: FrameProps): PrimaryAction {
  return {
    label: messages.value.challengeAcceptAction,
    waiting: sending,
    act: () => {
      actions.answer("accepted");
    },
  };
}

function toBook(bookId: string, actions: ChallengeActions): PrimaryAction {
  return {
    label: messages.value.challengeToBookAction,
    act: () => {
      actions.goTo(bookId);
    },
  };
}

function onward({ question }: Of<"question">, actions: ChallengeActions): PrimaryAction | undefined {
  return question.result === null ? undefined : { label: messages.value.nextQuestionAction, act: actions.next };
}

// The states from which the books are the way on.
const DONE: ReadonlySet<Kind> = new Set(["running", "checked", "met"]);

/** The way on from a run or from how it ended: none where there is no challenge. */
function leaving(view: ChallengeView, actions: ChallengeActions): PrimaryAction | undefined {
  if (view.kind === "running" && view.bookId !== null) {
    return toBook(view.bookId, actions);
  }
  return DONE.has(view.kind) ? toBooks(actions) : undefined;
}

function primaryOf(props: FrameProps): PrimaryAction | undefined {
  const { view, actions } = props;
  if (view.kind === "offered") {
    return accept(props);
  }
  return view.kind === "question" ? onward(view, actions) : leaving(view, actions);
}

/** The challenge screen in one of its states. */
export function ChallengeFrame(props: FrameProps): JSX.Element {
  const { view, notSaved, actions } = props;
  return (
    // Each state and each question is a screen of its own, so the focus moves to the top of it.
    <ScreenFrame
      key={view.kind === "question" ? view.id : view.kind}
      title={messages.value[titles[view.kind]]}
      back={actions.back}
      primary={primaryOf(props)}
    >
      <Body {...props} />
      <Alert message={notSaved ? "challengeNotSaved" : null} />
    </ScreenFrame>
  );
}

export function ChallengeScreen({ logic }: { readonly logic: Logic }): JSX.Element {
  const { challenge, navigation } = logic;
  return (
    <ChallengeFrame
      view={challenge.view.value}
      sending={challenge.sending.value}
      notSaved={challenge.notSaved.value}
      actions={{
        back: navigation.back,
        answer: challenge.answer,
        answerQuestion: challenge.answerQuestion,
        next: challenge.next,
        goTo: (bookId) => {
          if (bookId === null) {
            navigation.home();
          } else {
            logic.books.choose(bookId);
            navigation.open("book");
          }
        },
      }}
    />
  );
}
