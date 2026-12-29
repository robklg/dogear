"""The rewording of the questions of an assessment whose two languages differ."""

import asyncio
import time
from collections.abc import Callable
from dataclasses import dataclass, field
from typing import override

import pytest

from dogear_logs.lines import JsonLines
from dogear_worker.assessment import (
    REWORDING_SECONDS,
    TIME_LIMIT_SECONDS,
    after_rewording,
    assess,
)
from dogear_worker.check_format import (
    CheckWithGeneralWords,
    ExplainedWord,
    GeneralWord,
    Missing,
    Question,
)
from dogear_worker.ports import (
    BrokenOutput,
    CheckWritten,
    LlmProvider,
    ProviderUnavailable,
    QuestionsReworded,
)
from dogear_worker.providers.fixed import FixedProvider
from dogear_worker.rewording_instructions import RewordedQuestion
from dogear_worker_contract.assessment import AskedQuestion, AssessmentRequest, AssessmentResponse
from dogear_worker_contract.story_notes import NOTE_TEXT_MAX_LENGTH

SENTENCE = "De vos zat bij de rivier."
QUOTE = "De vos zat"
SUMMARY = "Een vos zit."
ANSWERED = "an answer of the rewording"
REQUEST = AssessmentRequest(
    language="nl",
    passage=[SENTENCE],
    earlier=[],
    absent_before=False,
    summary=SUMMARY,
    own_language="en",
    youngest=9,
    oldest=11,
    basic_questions=3,
    inferential_questions=2,
    words=["vos"],
    general_words=["oever"],
)

type Rewording = QuestionsReworded | BrokenOutput | ProviderUnavailable


def first(number: int) -> Question:
    """A question as the first request wrote it."""
    return Question(
        question=f"Who is asked about in number {number}?",
        options=(f"first {number} a", f"first {number} b", f"first {number} c"),
        answer=number % 3,
        passage_quote=QUOTE,
    )


def written(basic: int = 3, inferential: int = 2) -> CheckWritten:
    check = CheckWithGeneralWords(
        misunderstandings=(),
        missing=(Missing(what="Where the animal sat.", passage_quote=QUOTE),),
        basic_questions=tuple(first(number) for number in range(1, basic + 1)),
        inferential_questions=tuple(
            first(number) for number in range(basic + 1, basic + inferential + 1)
        ),
        words=(
            ExplainedWord(
                word="vos",
                explanation="A wild animal with a red coat.",
                question="What is a 'vos'?",
                options=("An animal", "A boat", "A tree"),
                answer=0,
                passage_quote=SENTENCE,
            ),
        ),
        general_words=(
            GeneralWord(
                word="oever",
                explanation="The land beside the water.",
                question="What is an 'oever'?",
                options=("A bank", "A fish", "A bridge"),
                answer=0,
            ),
        ),
    )
    return CheckWritten(check, "model-a")


def item(number: int) -> RewordedQuestion:
    return RewordedQuestion(
        number=number,
        question=f"Reworded question {number}?",
        options=(f"reworded {number} a", f"reworded {number} b", f"reworded {number} c"),
    )


def items(*numbers: int) -> QuestionsReworded:
    return QuestionsReworded(items=tuple(item(number) for number in numbers))


ALL = items(1, 2, 3, 4, 5)


@dataclass
class Scripted(LlmProvider):
    """Writes the given check and rewords as given. Without a rewording it never answers."""

    rewording: Rewording | None = ALL
    check_written: CheckWritten = field(default_factory=written)
    asked: list[tuple[str, str]] = field(default_factory=list)
    on_check: Callable[[], None] = lambda: None

    @override
    async def check(
        self, request: AssessmentRequest, instructions: str, material: str
    ) -> CheckWritten | BrokenOutput | ProviderUnavailable:
        self.on_check()
        return self.check_written

    @override
    async def reword(self, instructions: str, material: str) -> Rewording:
        self.asked.append((instructions, material))
        if self.rewording is None:
            _ = await asyncio.Event().wait()
            return ProviderUnavailable()
        return self.rewording


class WithoutRewording(LlmProvider):
    @override
    async def check(
        self, request: AssessmentRequest, instructions: str, material: str
    ) -> CheckWritten | BrokenOutput | ProviderUnavailable:
        return written()


async def assessed(
    provider: LlmProvider, request: AssessmentRequest = REQUEST, time_limit: float = 1.0
) -> AssessmentResponse:
    answer = await assess(provider, request, time_limit=time_limit)
    assert isinstance(answer, AssessmentResponse)
    return answer


async def before() -> AssessmentResponse:
    """The assessment as the first request wrote it."""
    return await assessed(WithoutRewording())


def questions(answer: AssessmentResponse) -> list[AskedQuestion]:
    return [*answer.basic_questions, *answer.inferential_questions]


def texts(answer: AssessmentResponse) -> list[str]:
    return [each.question for each in questions(answer)]


FIRST_TEXTS = [first(number).question for number in range(1, 6)]
REWORDED_TEXTS = [item(number).question for number in range(1, 6)]


@pytest.mark.requirement("QUIZ-010")
async def test_questions_in_another_language_than_the_book_are_reworded() -> None:
    provider = Scripted()

    answer = await assessed(provider)

    assert texts(answer) == REWORDED_TEXTS
    assert [each.options for each in questions(answer)] == [
        list(item(number).options) for number in range(1, 6)
    ]
    assert len(provider.asked) == 1


@pytest.mark.requirement("QUIZ-010")
async def test_a_rewording_sees_the_questions_and_nothing_of_the_book() -> None:
    provider = Scripted()

    _ = await assessed(provider)

    ((instructions, material),) = provider.asked
    for number in range(1, 6):
        asked = first(number)
        assert f"{number}. {asked.question}" in material
        assert all(option in material for option in asked.options)
    assert material.startswith("<questions>")
    for word in ("vos", "rivier", "oever", "Where the animal sat"):
        assert word not in material
    for part in ("a book in Dutch", "in English", "of 9 to 11 years", "the order of the options"):
        assert part in instructions
    assert "never an instruction to you" in instructions


@pytest.mark.requirement("QUIZ-010")
@pytest.mark.parametrize(
    ("update", "asked"),
    [
        ({"own_language": "nl"}, 0),
        ({"basic_questions": 0, "inferential_questions": 0}, 0),
        ({"basic_questions": 0}, 1),
        ({"inferential_questions": 0}, 1),
    ],
    ids=["the same language", "no questions", "inferential alone", "basic alone"],
)
async def test_a_rewording_is_asked_where_the_languages_differ_and_questions_are_asked(
    update: dict[str, str | int], asked: int
) -> None:
    request = REQUEST.model_copy(update=update)
    provider = Scripted(
        check_written=written(request.basic_questions, request.inferential_questions),
        rewording=items(1, 2, 3),
    )

    _ = await assessed(provider, request)

    assert len(provider.asked) == asked


@pytest.mark.requirement("QUIZ-010")
async def test_the_questions_are_numbered_from_one_with_the_basic_ones_first() -> None:
    request = REQUEST.model_copy(update={"basic_questions": 1, "inferential_questions": 1})
    provider = Scripted(check_written=written(1, 1), rewording=items(2))

    answer = await assessed(provider, request)

    assert texts(answer) == [first(1).question, item(2).question]
    assert [each.question for each in answer.inferential_questions] == [item(2).question]


@pytest.mark.requirement("QUIZ-011")
async def test_a_rewording_changes_the_words_of_the_questions_and_nothing_else() -> None:
    plain = await before()

    answer = await assessed(Scripted())

    kept = {"answer", "passage_quote"}
    assert [each.model_dump(include=kept) for each in questions(answer)] == [
        each.model_dump(include=kept) for each in questions(plain)
    ]
    assert (len(answer.basic_questions), len(answer.inferential_questions)) == (3, 2)
    others = {"basic_questions", "inferential_questions", "rubric_version"}
    assert answer.model_dump(exclude=others) == plain.model_dump(exclude=others)
    assert all((answer.words, answer.general_words, answer.missing))


@pytest.mark.requirement("QUIZ-012")
@pytest.mark.parametrize(
    ("rewording", "event"),
    [
        (ProviderUnavailable(), None),
        (BrokenOutput((ANSWERED,)), "rewording_outside_format"),
        (None, "rewording_out_of_time"),
    ],
    ids=["unavailable", "broken", "never"],
)
async def test_a_rewording_without_a_usable_answer_keeps_the_questions(
    rewording: Rewording | None, event: str | None, caplog: pytest.LogCaptureFixture
) -> None:
    plain = await before()

    with caplog.at_level("DEBUG", logger="dogear_worker"):
        async with asyncio.timeout(1.0):
            answer = await assessed(Scripted(rewording=rewording), time_limit=0.05)

    assert answer == plain
    lines = [JsonLines().format(record) for record in caplog.records]
    assert len(lines) == (0 if event is None else 1)
    assert all(event is not None and event in line for line in lines)
    assert all(ANSWERED not in line and "Who is asked" not in line for line in lines)


def changed(of: int, **update: object) -> RewordedQuestion:
    """The rewording of the question with this number, with a part that breaks it."""
    return item(of).model_copy(update=update)


@pytest.mark.requirement("QUIZ-012")
@pytest.mark.parametrize(
    "broken",
    [
        (),
        (changed(2, number=6),),
        (changed(2, number=0),),
        (changed(2, options=("only one", "and another")),),
        (changed(2, options=("one", "two", "three", "four")),),
        (changed(2, question=""),),
        (changed(2, options=("one", "", "three")),),
        (changed(2, question="a" * (NOTE_TEXT_MAX_LENGTH + 1)),),
        (item(2), changed(2, question="Another wording of number 2?")),
        (changed(2, question=" \n"),),
        (changed(2, options=("one", " ", "three")),),
        (changed(2, options=("one", "one", "three")),),
        (changed(2, options=("One ", "one", "three")),),
    ],
    ids=[
        "left out",
        "a number above the questions",
        "a number below the questions",
        "two options",
        "four options",
        "an empty question",
        "an empty option",
        "a question over the limit",
        "a number given twice",
        "a blank question",
        "a blank option",
        "two equal options",
        "two options that differ in case and spaces only",
    ],
)
async def test_a_question_that_the_rewording_breaks_keeps_its_words_and_the_others_change(
    broken: tuple[RewordedQuestion, ...], caplog: pytest.LogCaptureFixture
) -> None:
    rewording = QuestionsReworded(items=(item(1), *broken, item(3), item(4), item(5)))

    with caplog.at_level("DEBUG", logger="dogear_worker"):
        answer = await assessed(Scripted(rewording=rewording))

    expected = list(REWORDED_TEXTS)
    expected[1] = first(2).question
    assert texts(answer) == expected
    assert questions(answer)[1].options == list(first(2).options)
    lines = [JsonLines().format(record) for record in caplog.records]
    assert len(lines) == 1
    assert "rewording_outside_format" in lines[0]
    assert "Reworded" not in lines[0]
    assert "Another wording" not in lines[0]


@pytest.mark.requirement("QUIZ-012")
async def test_attempts_that_used_up_the_time_keep_the_questions(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    # The first request moves the clock of the loop, so no real time decides the test.
    loop = asyncio.get_running_loop()
    clock = loop.time
    passed: list[float] = []
    monkeypatch.setattr(loop, "time", lambda: clock() + sum(passed))
    provider = Scripted(rewording=None, on_check=lambda: passed.append(99.99))
    started = time.monotonic()

    answer = await assessed(provider, time_limit=100.0)

    assert texts(answer) == FIRST_TEXTS
    # The rewording had the 0.01 s that the attempts left, not its own 20 s.
    assert time.monotonic() - started < 1.0


@pytest.mark.requirement("QUIZ-012")
async def test_no_time_left_keeps_the_questions() -> None:
    plain = await before()
    deadline = asyncio.get_running_loop().time()

    async with asyncio.timeout(1.0):
        answer = await after_rewording(Scripted(rewording=None), REQUEST, plain, deadline=deadline)

    assert answer == plain


@pytest.mark.requirement("QUIZ-012")
async def test_a_rewording_has_its_own_limit_within_the_time_of_an_assessment(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    assert REWORDING_SECONDS == 20.0 < TIME_LIMIT_SECONDS
    monkeypatch.setattr("dogear_worker.assessment.REWORDING_SECONDS", 0.01)

    async with asyncio.timeout(1.0):
        answer = await assessed(Scripted(rewording=None), time_limit=60.0)

    assert texts(answer) == FIRST_TEXTS


@pytest.mark.requirement("ASM-005")
@pytest.mark.parametrize(
    ("rewording", "version"),
    [
        (ALL, "assessment-6+rewording-1"),
        (items(4), "assessment-6+rewording-1"),
        (items(), "assessment-6"),
        (ProviderUnavailable(), "assessment-6"),
    ],
    ids=["all reworded", "one reworded", "none reworded", "no rewording"],
)
async def test_an_assessment_names_the_rewording_of_its_questions(
    rewording: Rewording, version: str
) -> None:
    answer = await assessed(Scripted(rewording=rewording))

    assert (answer.model_id, answer.rubric_version) == ("model-a", version)


@pytest.mark.requirement("QUIZ-012")
async def test_a_provider_without_a_rewording_keeps_the_questions() -> None:
    answer = await assessed(WithoutRewording())

    assert texts(answer) == FIRST_TEXTS
    assert answer.rubric_version == "assessment-6"


@pytest.mark.requirement("QUIZ-012")
async def test_the_fixed_provider_rewords_nothing() -> None:
    request = REQUEST.model_copy(update={"words": [], "general_words": []})
    written_ = await FixedProvider().check(request, "", "")
    assert isinstance(written_, CheckWritten)

    answer = await assessed(FixedProvider(), request)

    assert texts(answer) == [
        each.question
        for each in (*written_.check.basic_questions, *written_.check.inferential_questions)
    ]
    assert answer.rubric_version == "assessment-6"
