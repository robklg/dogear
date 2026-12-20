"""The range of a score, which the domain and the HTTP contract each state.

An assessment that the domain records is one that the core server can answer
with: a narrower range in the HTTP contract would turn a stored fact into a
fault.
"""

from datetime import UTC, datetime
from uuid import UUID

from pydantic import ValidationError

from dogear_api import models
from dogear_domain.assessment import Origin, parse_origin, record_assessment
from dogear_domain.identifiers import AssessmentId, SummaryId
from dogear_domain.rejection import Rejected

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


def http_contract_accepts(score: int) -> bool:
    try:
        _ = models.Assessment(score=score)
    except ValidationError:
        return False
    return True


def test_the_http_contract_and_the_domain_accept_the_same_scores() -> None:
    differing = [score for score in SCORES if http_contract_accepts(score) != domain_accepts(score)]

    assert differing == []
