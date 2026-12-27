"""Identifiers of facts. Each is its own type, so one cannot stand in for another."""

from typing import NewType
from uuid import UUID

AccountId = NewType("AccountId", UUID)
BookId = NewType("BookId", UUID)
ReadingSessionId = NewType("ReadingSessionId", UUID)
SummaryId = NewType("SummaryId", UUID)
AssessmentId = NewType("AssessmentId", UUID)
ScanId = NewType("ScanId", UUID)
QuestionId = NewType("QuestionId", UUID)
UnknownWordId = NewType("UnknownWordId", UUID)
ChallengeId = NewType("ChallengeId", UUID)
