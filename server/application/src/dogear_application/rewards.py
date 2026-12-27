"""What an account earned with what it read, and its streak."""

from dataclasses import dataclass

from dogear_application.ports import Database
from dogear_application.quiz import history_of, quiz_of
from dogear_derived.score import balance, total_earned
from dogear_derived.streak import Streak, last_streak
from dogear_domain.accounts import Account


@dataclass(frozen=True, slots=True)
class Standing:
    """What an account has, derived from all its reading sessions."""

    balance: int
    # The one that ends on the last streak day, however long ago: the reader's
    # date tells whether it still stands.
    streak: Streak | None


@dataclass(frozen=True, slots=True)
class RewardUseCases:
    database: Database

    async def standing(self, principal: Account) -> Standing:
        async with self.database.begin() as work:
            history = await history_of(work, principal)
            if all(session.day is None for session in history.sessions):
                return Standing(0, None)
            # Also those without a day: they tell the speed of the reader.
            await history.prepare(work, history.sessions)
            scores = [(await quiz_of(work, history, each)).score for each in history.sessions]
            counting = await history.of_streak_days(work, history.sessions)
        earned = total_earned(score for score in scores if score is not None)
        days = [session.day for session in counting if session.day is not None]
        return Standing(balance(earned), last_streak(days))

    async def balance(self, principal: Account) -> int:
        """The points that the account has."""
        return (await self.standing(principal)).balance
