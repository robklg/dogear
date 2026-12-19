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
from dogear_domain.identifiers import AssessmentId
from dogear_domain.rejection import Rejected

FIRST_RETRY_DELAY = timedelta(seconds=30)
LONGEST_RETRY_DELAY = timedelta(hours=1)
# Beyond this many attempts the doubled delay exceeds the longest one.
ATTEMPTS_TO_LONGEST_DELAY = 7

type AnswerRejection = OriginRejection | ScoreRejection | Literal["assessor_unavailable"]


def retry_delay(attempts: int) -> timedelta:
    """The wait before the next attempt doubles with every failure, up to a limit."""
    if attempts >= ATTEMPTS_TO_LONGEST_DELAY:
        return LONGEST_RETRY_DELAY
    return FIRST_RETRY_DELAY * (1 << attempts)


@dataclass(frozen=True, slots=True)
class AssessmentUseCases:
    database: Database
    assessor: SummaryAssessor
    identifiers: Identifiers
    clock: Clock

    async def assess_next(self) -> bool:
        """Handle one pending assessment that is due. Return False when none is."""
        async with self.database.begin() as work:
            pending = await work.assessments.claim(self.clock.now())
            if pending is None:
                return False
            assessment = self.judged(pending, await self.assessor.assess(pending.text))
            if isinstance(assessment, Rejected):
                until = self.clock.now() + retry_delay(pending.attempts)
                await work.assessments.postpone(pending, until)
            else:
                await work.assessments.record(assessment)
            return True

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
