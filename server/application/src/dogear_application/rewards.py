"""What an account earned with what it read."""

from dataclasses import dataclass

from dogear_application.ports import Database
from dogear_application.quiz import history_of, quiz_of
from dogear_derived.score import balance, total_earned
from dogear_domain.accounts import Account


@dataclass(frozen=True, slots=True)
class RewardUseCases:
    database: Database

    async def balance(self, principal: Account) -> int:
        """The points that the account has, derived from all its reading sessions."""
        async with self.database.begin() as work:
            history = await history_of(work, principal)
            if all(session.day is None for session in history.sessions):
                return 0
            # Also those without a day: they tell the speed of the reader.
            await history.gather(work, history.sessions)
            scores = [(await quiz_of(work, history, each)).score for each in history.sessions]
        return balance(total_earned(score for score in scores if score is not None))
