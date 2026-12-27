"""Challenges: what was offered to a reader, and what they answered.

The offer keeps the numbers that it told. Whether a challenge is met is derived.
"""

from collections.abc import Sequence
from dataclasses import dataclass
from datetime import date, datetime
from typing import Final, Literal

from dogear_domain.identifiers import AccountId, BookId, ChallengeId
from dogear_domain.rejection import Rejected

type ChallengeKind = Literal["reading_speed", "weekly_reading_time", "earlier_words"]
KINDS: Final[tuple[ChallengeKind, ...]] = ("reading_speed", "weekly_reading_time", "earlier_words")
type ChallengeChoice = Literal["accepted", "postponed", "skipped"]
CHOICES: Final[tuple[ChallengeChoice, ...]] = ("accepted", "postponed", "skipped")
type ChallengeAnswerRejection = Literal["challenge_answered", "challenge_replaced"]


def kind_named(name: str) -> ChallengeKind | None:
    return next((kind for kind in KINDS if kind == name), None)


def choice_named(name: str) -> ChallengeChoice | None:
    return next((choice for choice in CHOICES if choice == name), None)


@dataclass(frozen=True, slots=True)
class ChallengeOffer:
    """A challenge as the app put it to a reader on a day."""

    id: ChallengeId
    account: AccountId
    kind: ChallengeKind
    offered_at: datetime
    offered_on: date
    # What it asks, in the unit of its kind.
    target: int
    # What the reader mostly does, in the same unit, where its kind names it.
    usual: int | None = None
    book: BookId | None = None


@dataclass(frozen=True, slots=True)
class ChallengeAnswer:
    choice: ChallengeChoice
    answered_at: datetime
    # The date where the reader was.
    day: date


def final_answer(answers: Sequence[ChallengeAnswer]) -> ChallengeAnswer | None:
    """The acceptance or the skip. A postponement leaves the offer open."""
    return next((each for each in answers if each.choice != "postponed"), None)


def acceptance(answers: Sequence[ChallengeAnswer]) -> ChallengeAnswer | None:
    found = final_answer(answers)
    return found if found is not None and found.choice == "accepted" else None


def answer_challenge(
    answers: Sequence[ChallengeAnswer], new: ChallengeAnswer, *, replaced: bool
) -> Sequence[ChallengeAnswer] | Rejected[ChallengeAnswerRejection]:
    """The answers of an offer after a new one. A repeat gives the recorded ones.

    `replaced` says whether the account has a newer offer.
    """
    final = final_answer(answers)
    if final is not None:
        return tuple(answers) if final.choice == new.choice else Rejected("challenge_answered")
    if replaced:
        return Rejected("challenge_replaced")
    repeated = new.choice == "postponed" and any(each.day == new.day for each in answers)
    return tuple(answers) if repeated else (*answers, new)
