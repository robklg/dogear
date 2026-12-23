from pathlib import Path

import pytest

from evals.cases import Kind, load_text
from evals.instructions import CheckAnswer, Missing, Misunderstanding, Question
from evals.scoring import Score, score
from evals.tests.samples import write_text


class Judge:
    """Says what a test gives it, and keeps what it was asked."""

    def __init__(self, *, says: bool | None = False) -> None:
        self.says: bool | None = says
        self.asked: list[tuple[str, str]] = []

    async def same(self, first: str, second: str) -> bool | None:
        self.asked.append((first, second))
        return self.says

    async def concerns(self, question: str, matter: str) -> bool | None:
        return await self.same(question, matter)


def wrong(summary_quote: str, passage_quote: str) -> Misunderstanding:
    return Misunderstanding(
        explanation="wrong", summary_quote=summary_quote, passage_quote=passage_quote
    )


def left_out(passage_quote: str) -> Missing:
    return Missing(what="something", passage_quote=passage_quote)


def question(passage_quote: str) -> Question:
    return Question(
        question="Who came?", options=("a", "b"), answer=0, about="who", passage_quote=passage_quote
    )


def answer(
    misunderstandings: tuple[Misunderstanding, ...] = (),
    missing: tuple[Missing, ...] = (),
    questions: tuple[Question, ...] = (),
) -> CheckAnswer:
    return CheckAnswer(misunderstandings=misunderstandings, missing=missing, questions=questions)


async def scored(
    tmp_path: Path, kind: Kind, given: CheckAnswer, judge: Judge | None = None
) -> Score | None:
    text = load_text(write_text(tmp_path / kind))
    summary = next(summary for summary in text.summaries if summary.kind == kind)
    return await score(text, summary, given, judge or Judge())


IDEAL: dict[Kind, CheckAnswer] = {
    "complete": answer(),
    "missing": answer(
        missing=(left_out("the dog had chewed the corner of the map"),),
        questions=(question("the dog had chewed the corner"),),
    ),
    "mistake": answer(misunderstandings=(wrong("A cat came", "A crow tapped on the window"),)),
    "invented": answer(misunderstandings=(wrong("a man gave her a lamp", ""),)),
}


@pytest.mark.parametrize("kind", list(IDEAL))
async def test_the_ideal_answer_finds_the_fault_and_accuses_nobody(
    tmp_path: Path, kind: Kind
) -> None:
    judge = Judge()

    result = await scored(tmp_path, kind, IDEAL[kind], judge)

    found = None if kind == "complete" else True
    assert result == Score(found=found, accused=False, needless=False, unfounded=0)
    assert judge.asked == []


@pytest.mark.parametrize("kind", ["missing", "mistake", "invented"])
async def test_an_empty_answer_finds_nothing(tmp_path: Path, kind: Kind) -> None:
    result = await scored(tmp_path, kind, answer())

    assert result == Score(found=False, accused=False, needless=False, unfounded=0)


async def test_an_answer_that_marks_everything_as_wrong_accuses(tmp_path: Path) -> None:
    everything = answer(
        misunderstandings=(
            wrong("A crow came", "A crow tapped on the window"),
            wrong("The dog chewd a corner", "the dog had chewed the corner"),
        )
    )

    result = await scored(tmp_path, "complete", everything)

    assert result == Score(found=None, accused=True, needless=False, unfounded=0)


async def test_an_entry_beside_the_fault_accuses_even_when_the_fault_is_found(
    tmp_path: Path,
) -> None:
    both = answer(
        misunderstandings=(
            wrong("A cat came at night", ""),
            wrong("The dog chewed it", "the dog had chewed the corner"),
        )
    )

    result = await scored(tmp_path, "mistake", both)

    assert result == Score(found=True, accused=True, needless=False, unfounded=0)


@pytest.mark.parametrize(
    "quote",
    ["a CROW  tapped, on the window!", "tapped on the window at night. Noor opened it"],
    ids=["case, spacing and punctuation", "an overlap"],
)
async def test_a_quote_matches_the_words_that_it_shares(tmp_path: Path, quote: str) -> None:
    judge = Judge()

    result = await scored(
        tmp_path, "mistake", answer(misunderstandings=(wrong("?", quote),)), judge
    )

    assert result is not None
    assert result.found
    assert judge.asked == []


async def test_the_judge_is_asked_where_the_quotes_do_not_settle_it(tmp_path: Path) -> None:
    judge = Judge(says=True)
    invented = answer(misunderstandings=(wrong("the lamp", "a lamp at the mill"),))

    result = await scored(tmp_path, "mistake", invented, judge)

    assert result == Score(found=True, accused=False, needless=False, unfounded=2)
    assert len(judge.asked) == 1
    assert "cat" in judge.asked[0][1]


async def test_what_a_complete_summary_is_said_to_lack_is_counted(tmp_path: Path) -> None:
    listed = answer(missing=(left_out("A crow tapped"), left_out("Noor walked")))

    result = await scored(tmp_path, "complete", listed)

    assert result == Score(
        found=None, accused=False, needless=False, unfounded=0, listed_as_missing=2
    )


async def test_a_question_on_a_complete_summary_is_needless(tmp_path: Path) -> None:
    result = await scored(tmp_path, "complete", answer(questions=(question("A crow tapped"),)))

    assert result == Score(found=None, accused=False, needless=True, unfounded=0)


@pytest.mark.parametrize("about_the_fault", [True, False])
async def test_a_question_on_something_else_is_needless(
    tmp_path: Path, *, about_the_fault: bool
) -> None:
    judge = Judge(says=about_the_fault)
    asked = answer(
        missing=(left_out("the dog had chewed the corner"),),
        questions=(question("Noor walked to the old mill"),),
    )

    result = await scored(tmp_path, "missing", asked, judge)

    assert result is not None
    assert result.needless is not about_the_fault


@pytest.mark.requirement("EVAL-002")
async def test_an_answer_that_the_judge_cannot_settle_has_no_score(tmp_path: Path) -> None:
    unsettled = answer(misunderstandings=(wrong("the lamp", ""),))

    assert await scored(tmp_path, "mistake", unsettled, Judge(says=None)) is None
