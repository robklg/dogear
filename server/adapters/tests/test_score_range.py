"""The range of a score, which the domain and the worker contract each state.

The core server refuses a score that the domain rejects and asks the worker
again. A worker contract with a wider range would let that go on without end.
"""

from datetime import UTC, datetime
from uuid import UUID

from pydantic import ValidationError

from dogear_domain.assessment import Origin, parse_origin, record_assessment
from dogear_domain.identifiers import AssessmentId, SummaryId
from dogear_domain.rejection import Rejected
from dogear_worker_contract.summary_assessment import SummaryAssessmentResponse

# Past both bounds of either range, also when one of the two moves.
SCORES = range(-3, 301)
NOW = datetime(2026, 3, 14, 16, 30, tzinfo=UTC)


def origin() -> Origin:
    parsed = parse_origin("model-a", "summary-1")
    assert not isinstance(parsed, Rejected)
    return parsed


def domain_accepts(score: int) -> bool:
    recorded = record_assessment(
        AssessmentId(UUID(int=1)), SummaryId(UUID(int=2)), score, origin(), now=NOW
    )
    return not isinstance(recorded, Rejected)


def worker_contract_accepts(score: int) -> bool:
    try:
        _ = SummaryAssessmentResponse(score=score, model_id="model-a", rubric_version="summary-1")
    except ValidationError:
        return False
    return True


def test_the_worker_contract_and_the_domain_accept_the_same_scores() -> None:
    differing = [
        score for score in SCORES if worker_contract_accepts(score) != domain_accepts(score)
    ]

    assert differing == []
