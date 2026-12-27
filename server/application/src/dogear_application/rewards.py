"""What an account earned with what it read and did, and its streak."""

from collections.abc import Sequence
from dataclasses import dataclass

from dogear_application.ports import Database, StoredChallenge, UnitOfWork
from dogear_application.quiz import history_of, quiz_of
from dogear_derived.challenges import Attempt, answered_of, met_challenges, points_of
from dogear_derived.score import balance, total_earned
from dogear_derived.streak import Streak, last_streak
from dogear_domain.accounts import Account
from dogear_domain.challenges import acceptance


@dataclass(frozen=True, slots=True)
class Standing:
    """What an account has, derived from all its reading sessions."""

    balance: int
    # The one that ends on the last streak day, however long ago: the reader's
    # date tells whether it still stands.
    streak: Streak | None


async def attempts_of(work: UnitOfWork, accepted: Sequence[StoredChallenge]) -> Sequence[Attempt]:
    """The accepted challenges with the answers to their questions, in one query."""
    if not accepted:
        return []
    questions = await work.challenges.questions_of([each.offer.id for each in accepted])
    return [
        Attempt(
            each.offer,
            each.answers,
            answered_of(
                [(asked.question, asked.answer) for asked in questions.get(each.offer.id, ())]
            ),
        )
        for each in accepted
    ]


@dataclass(frozen=True, slots=True)
class RewardUseCases:
    database: Database

    async def standing(self, principal: Account) -> Standing:
        async with self.database.begin() as work:
            history = await history_of(work, principal)
            accepted = [
                each
                for each in await work.challenges.of_reader(principal.id)
                if acceptance(each.answers) is not None
            ]
            attempts = await attempts_of(work, accepted)
            if all(session.day is None for session in history.sessions):
                # Only a check of words is met without a reading session.
                of_challenges = points_of(met_challenges(attempts, []))
                return Standing(balance(total_earned([], of_challenges)), None)
            # Also those without a day: they tell the speed of the reader.
            await history.prepare(work, history.sessions)
            scores = [(await quiz_of(work, history, each)).score for each in history.sessions]
            counting = await history.of_streak_days(work, history.sessions)
            reads = await history.reads(work, history.sessions) if attempts else ()
        earned = total_earned(
            (score for score in scores if score is not None),
            points_of(met_challenges(attempts, reads)),
        )
        days = [session.day for session in counting if session.day is not None]
        return Standing(balance(earned), last_streak(days))

    async def balance(self, principal: Account) -> int:
        """The points that the account has."""
        return (await self.standing(principal)).balance
