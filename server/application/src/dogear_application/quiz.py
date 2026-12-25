"""What a reader is shown of an assessment: its questions and the score."""

from collections.abc import Sequence
from dataclasses import dataclass
from datetime import date

from dogear_application.ports import UnitOfWork
from dogear_derived.reading import reading_time
from dogear_derived.score import Score, score, understanding
from dogear_derived.tiers import tier_of
from dogear_domain.assessment import Question
from dogear_domain.reading import HandedInReadingSession, Scan


@dataclass(frozen=True, slots=True)
class QuestionState:
    question: Question
    # The option that the reader chose, if they have answered.
    chosen: int | None


@dataclass(frozen=True, slots=True)
class QuizView:
    """The questions on a handed-in reading session, and its score."""

    questions: Sequence[QuestionState]
    # Whether questions can still come.
    awaited: bool
    score: Score

    @property
    def is_open(self) -> bool:
        """Whether a question waits for its answer."""
        return any(each.chosen is None for each in self.questions)


async def quiz_of(
    work: UnitOfWork, session: HandedInReadingSession, scans: Sequence[Scan], today: date
) -> QuizView:
    """The quiz of a reading session, with `scans` holding every scan of it."""
    account = await work.accounts.account(session.reader)
    if account is None:
        raise LookupError(f"reading session {session.id} names no stored account")
    assessment = await work.assessments.of_session(session.id)
    answers = await work.assessments.answers(session.id)
    scanned = any(scan.session == session.id and scan.pages for scan in scans)
    pending = await work.assessments.pending_of(session.id)
    # Until the device tells that the pages are complete, a photo can still come.
    untold = pending is not None and pending.language is None
    photographed = scanned or untold
    chosen = {answer.question: answer.option for answer in answers}
    questions = () if assessment is None else assessment.questions
    return QuizView(
        questions=[QuestionState(each, chosen.get(each.id)) for each in questions],
        awaited=photographed and pending is not None,
        score=score(
            reading_time(session),
            tier_of(account, today),
            understanding(assessment, answers),
            photographed=photographed,
        ),
    )
