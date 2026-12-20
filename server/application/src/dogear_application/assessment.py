"""Having pending summaries assessed by the assessment worker.

A pending assessment is a row in the database, so it survives a restart of
the core server and an outage of the worker.
"""

from dataclasses import dataclass
from datetime import timedelta
from typing import Literal

from dogear_application.ports import (
    Clock,
    Database,
    Identifiers,
    Judgement,
    PendingAssessment,
    SummaryAssessor,
)
from dogear_domain.assessment import (
    Assessment,
    OriginRejection,
    ScoreRejection,
    parse_origin,
    record_assessment,
)
from dogear_domain.identifiers import AssessmentId, SummaryId
from dogear_domain.rejection import Rejected

# The longest that the assessment worker may take for one answer.
ATTEMPT_TIME_LIMIT = timedelta(seconds=120)
# An attempt is over before its assessment is due again, so no attempt is made twice at once.
FIRST_RETRY_DELAY = ATTEMPT_TIME_LIMIT + timedelta(seconds=30)
LONGEST_RETRY_DELAY = timedelta(hours=1)
# Beyond this many attempts the doubled delay exceeds the longest one.
ATTEMPTS_TO_LONGEST_DELAY = 5

type AnswerRejection = OriginRejection | ScoreRejection | Literal["assessor_unavailable"]


def retry_delay(attempts: int) -> timedelta:
    """The wait before the next attempt doubles with every failure, up to a limit."""
    if attempts >= ATTEMPTS_TO_LONGEST_DELAY:
        return LONGEST_RETRY_DELAY
    return FIRST_RETRY_DELAY * (1 << attempts)


@dataclass(frozen=True, slots=True)
class Assessed:
    summary: SummaryId


@dataclass(frozen=True, slots=True)
class Postponed:
    """The worker gave no usable answer. The assessment stays pending."""

    summary: SummaryId
    code: AnswerRejection
    # The attempts so far, this one included.
    attempts: int

    @property
    def keeps_failing(self) -> bool:
        """The wait before the next attempt is the longest one: no short outage."""
        return retry_delay(self.attempts - 1) == LONGEST_RETRY_DELAY


@dataclass(frozen=True, slots=True)
class AssessmentUseCases:
    database: Database
    assessor: SummaryAssessor
    identifiers: Identifiers
    clock: Clock

    async def assess_next(self) -> Assessed | Postponed | None:
        """Handle one pending assessment that is due. Return None when none is.

        The attempt is stored before the worker is asked, and no unit of work
        is open during the question. An attempt that ends in a fault, or with
        the process, is thus tried again after its wait.
        """
        pending = await self.take()
        if pending is None:
            return None
        assessment = self.judged(pending, await self.assessor.assess(pending.text))
        if isinstance(assessment, Rejected):
            return Postponed(pending.summary, assessment.code, pending.attempts + 1)
        async with self.database.begin() as work:
            await work.assessments.record(assessment)
        return Assessed(pending.summary)

    async def take(self) -> PendingAssessment | None:
        """Count an attempt for one assessment that is due and make it due after its wait."""
        async with self.database.begin() as work:
            now = self.clock.now()
            pending = await work.assessments.claim(now)
            if pending is not None:
                await work.assessments.postpone(pending, now + retry_delay(pending.attempts))
            return pending

    def judged(
        self, pending: PendingAssessment, answer: Judgement | Rejected[AnswerRejection]
    ) -> Assessment | Rejected[AnswerRejection]:
        if isinstance(answer, Rejected):
            return answer
        origin = parse_origin(answer.model, answer.rubric)
        if isinstance(origin, Rejected):
            return origin
        return record_assessment(
            AssessmentId(self.identifiers.new()),
            pending.summary,
            answer.score,
            origin,
            self.clock.now(),
        )
