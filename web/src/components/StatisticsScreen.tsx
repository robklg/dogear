import { Fragment, type JSX } from "preact";

import type { LanguageCode, Line, Logic, ShownGraph, ShownOverTime } from "../logic";
import { fill, messages } from "../messages";
import { Chip } from "./ui/Chip";
import { SelectField } from "./ui/Field";
import { Icon } from "./ui/Icon";
import { Link } from "./ui/Link";
import { BarGraph, LineGraph } from "./ui/Graph";
import { Status } from "./ui/Notice";
import { ScreenFrame } from "./ui/ScreenFrame";
import { Statistics } from "./ui/Statistics";

function textOf({ message, values }: Line): string {
  return fill(messages.value[message], values);
}

type Months = ShownOverTime["months"];

/** The level of the headings of the parts: one lower where a page holds several screens, as the gallery does. */
type Heading = "h2" | "h3";

interface PanelProps {
  readonly line: ShownGraph["lines"][number];
  readonly marks: ShownGraph["marks"];
  readonly low: boolean;
  /** Given to the lowest drawn panel. */
  readonly months: Months | null;
}

/** One panel of a graph: its newest average, its sentence and its line. */
function Panel({ line: { name, newest, change, plot }, marks, low, months }: PanelProps): JSX.Element {
  return (
    <div class="graph-panel">
      {newest === null ? <p class="graph-name">{messages.value[name]}</p> : <Statistics statistics={[newest]} />}
      <p>{textOf(change)}</p>
      {plot === null ? null : (
        <LineGraph
          name={textOf(plot.name)}
          top={plot.top}
          points={plot.points}
          marks={marks}
          low={low}
          months={months}
        />
      )}
    </div>
  );
}

interface SkillGraphProps {
  readonly graph: ShownGraph;
  readonly months: Months;
  readonly heading: Heading;
}

/** The graph of a skill: its panels on one time axis. */
function SkillGraph({ graph, months, heading: Title }: SkillGraphProps): JSX.Element {
  const lowest = graph.lines.findLast(({ plot }) => plot !== null);
  return (
    <section class="part">
      <Title class="part-title">{messages.value[graph.title]}</Title>
      {graph.hint === null ? null : <p class="hint">{textOf(graph.hint)}</p>}
      {graph.lines.map((line, place) => (
        <Panel
          key={line.key}
          line={line}
          marks={graph.marks}
          low={place > 0}
          months={line === lowest ? months : null}
        />
      ))}
    </section>
  );
}

type WeeksProps = Pick<ShownOverTime, "weeksTitle" | "weeks" | "months"> & { readonly heading: Heading };

function Weeks({ weeksTitle, weeks, months, heading: Title }: WeeksProps): JSX.Element {
  const text = messages.value;
  const { minutes, days, now } = weeks;
  return (
    <section class="part">
      <Title class="part-title">{textOf(weeksTitle)}</Title>
      <h3>{text.weeksNow}</h3>
      <Statistics statistics={now} />
      <h3>{text[minutes.title]}</h3>
      <BarGraph name={textOf(minutes.name)} top={minutes.top} heights={minutes.heights} months={null} />
      <h3>{text[days.title]}</h3>
      <BarGraph name={textOf(days.name)} top={days.top} heights={days.heights} months={months} />
    </section>
  );
}

/** The books that start in the graphs, with the numbers of their marks. */
type StartsProps = Pick<ShownOverTime, "booksTitle" | "books"> & { readonly heading: Heading };

function Starts({ booksTitle, books, heading: Title }: StartsProps): JSX.Element | null {
  return books.length === 0 ? null : (
    <section class="part">
      <Title class="part-title">{textOf(booksTitle)}</Title>
      <ol class="graph-books">
        {books.map(({ number, ...line }) => (
          <li key={number}>{textOf(line)}</li>
        ))}
      </ol>
    </section>
  );
}

interface OverTimeProps {
  readonly shown: ShownOverTime;
  readonly chooseLanguage: (language: LanguageCode) => void;
  readonly chooseAverage: (count: string) => void;
  readonly heading?: Heading;
}

type AboveProps = Pick<OverTimeProps, "shown" | "chooseLanguage">;

/** The choice of the book language of the graphs of the skills. */
function Languages({ shown, chooseLanguage }: AboveProps): JSX.Element | null {
  return shown.languages.length === 0 ? null : (
    <div class="chips" role="group" aria-label={messages.value.graphLanguages}>
      {shown.languages.map(({ code, name, chosen }) => (
        <Chip
          key={code}
          label={name}
          pressed={chosen}
          press={() => {
            chooseLanguage(code);
          }}
        />
      ))}
    </div>
  );
}

interface LeadProps extends AboveProps {
  readonly withLanguages: boolean;
  readonly withAverage: boolean;
}

/** What stands above a graph of a skill: the choice of the language and what a point of a line of averages is. */
function Lead({ shown, chooseLanguage, withLanguages, withAverage }: LeadProps): JSX.Element {
  return (
    <div class="part">
      {withLanguages ? <Languages shown={shown} chooseLanguage={chooseLanguage} /> : null}
      {withAverage ? <p class="hint">{textOf(shown.average)}</p> : null}
    </div>
  );
}

/** The statistics over time as they show. It takes shown data, so the gallery draws it without a core server. */
export function OverTime({ shown, chooseLanguage, chooseAverage, heading = "h2" }: OverTimeProps): JSX.Element {
  const text = messages.value;
  const { front, others, weeks, months, books } = shown;
  const skill = (graph: ShownGraph): JSX.Element => (
    <SkillGraph key={graph.skill} graph={graph} months={months} heading={heading} />
  );
  // What a point of a line is stands above the first graph of averages, and the choice of a language above the
  // first graph of a skill.
  const firstAverage = [...front, ...others].find(({ isAverage }) => isAverage);
  const above = (graphs: ShownOverTime["front"], isFirst: boolean): JSX.Element[] =>
    graphs.map((graph, place) => {
      const withLanguages = isFirst && place === 0;
      const withAverage = graph === firstAverage;
      return (
        <Fragment key={graph.skill}>
          {withLanguages || withAverage ? (
            <Lead
              shown={shown}
              chooseLanguage={chooseLanguage}
              withLanguages={withLanguages}
              withAverage={withAverage}
            />
          ) : null}
          {skill(graph)}
        </Fragment>
      );
    });
  return (
    <div class="over-time">
      {above(front, true)}
      <Weeks weeksTitle={shown.weeksTitle} weeks={weeks} months={months} heading={heading} />
      {above(others, front.length === 0)}
      {shown.averageChoices.length === 0 ? null : (
        <div class="part">
          <SelectField
            label={text.averageLabel}
            value={String(shown.averageOver)}
            options={shown.averageChoices}
            onChange={chooseAverage}
          />
        </div>
      )}
      <Starts booksTitle={shown.booksTitle} books={books} heading={heading} />
    </div>
  );
}

/** The way from the statistics to the collection (SCREEN-074). */
export function CollectionLink({ href, open }: { readonly href: string; readonly open: () => void }): JSX.Element {
  return (
    <Link href={href} open={open}>
      <Icon name="words" />
      {messages.value.collectionTitle}
    </Link>
  );
}

export function StatisticsScreen({ logic }: { readonly logic: Logic }): JSX.Element {
  const { statisticsOverTime, navigation } = logic;
  const shown = statisticsOverTime.shown.value;
  return (
    <ScreenFrame title={messages.value.statisticsTitle} back={navigation.back}>
      <Status message={statisticsOverTime.notice.value} />
      {shown === null ? null : (
        <CollectionLink
          href={navigation.pathOf("collection")}
          open={() => {
            navigation.open("collection");
          }}
        />
      )}
      {shown === null ? null : (
        <OverTime
          shown={shown}
          chooseLanguage={statisticsOverTime.chooseLanguage}
          chooseAverage={statisticsOverTime.chooseAverage}
        />
      )}
    </ScreenFrame>
  );
}
