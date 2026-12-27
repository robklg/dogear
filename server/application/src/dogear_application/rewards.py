"""What an account earned with what it read and did, its streak, and what it spends it on."""

from collections.abc import Sequence
from collections.abc import Set as AbstractSet
from dataclasses import dataclass, replace
from datetime import date

from dogear_application.ports import Clock, Database, StoredChallenge, UnitOfWork
from dogear_application.quiz import history_of, quiz_of
from dogear_derived.challenges import (
    Attempt,
    MetChallenge,
    answered_of,
    met_challenges,
    points_of,
)
from dogear_derived.score import balance, total_earned
from dogear_derived.streak import Streak, last_streak, longest_streak
from dogear_derived.themes import (
    FURTHER_THEMES,
    ConditionKind,
    Entry,
    Reached,
    books_finished,
    entry_of,
    is_owned,
    purchase_refusal,
)
from dogear_domain.accounts import (
    FREE_THEMES,
    Account,
    Theme,
    ThemePurchase,
    ThemePurchaseRejection,
    ThemeRejection,
)
from dogear_domain.challenges import acceptance
from dogear_domain.rejection import Rejected


@dataclass(frozen=True, slots=True)
class Standing:
    """What an account has, derived from all its reading sessions."""

    balance: int
    # The one that ends on the last streak day, however long ago: the reader's
    # date tells whether it still stands.
    streak: Streak | None


@dataclass(frozen=True, slots=True)
class Earnings:
    """What the facts of an account give, and what it bought."""

    earned: int
    streak_days: Sequence[date]
    met: Sequence[MetChallenge]
    purchases: Sequence[ThemePurchase]

    @property
    def balance(self) -> int:
        return balance(self.earned, sum(each.price for each in self.purchases))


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


async def earnings_of(work: UnitOfWork, principal: Account) -> Earnings:
    """Derived from all reading sessions of the account, in a fixed number of queries."""
    purchases = await work.purchases.of_account(principal.id)
    history = await history_of(work, principal)
    accepted = [
        each
        for each in await work.challenges.of_reader(principal.id)
        if acceptance(each.answers) is not None
    ]
    attempts = await attempts_of(work, accepted)
    if all(session.day is None for session in history.sessions):
        # Only a check of words is met without a reading session.
        met = met_challenges(attempts, [])
        return Earnings(total_earned([], points_of(met)), [], met, purchases)
    # Also those without a day: they tell the speed of the reader.
    await history.prepare(work, history.sessions)
    scores = [(await quiz_of(work, history, each)).score for each in history.sessions]
    counting = await history.of_streak_days(work, history.sessions)
    reads = await history.reads(work, history.sessions) if attempts else ()
    met = met_challenges(attempts, reads)
    earned = total_earned((score for score in scores if score is not None), points_of(met))
    days = [session.day for session in counting if session.day is not None]
    return Earnings(earned, days, met, purchases)


@dataclass(frozen=True, slots=True)
class RewardUseCases:
    database: Database

    async def standing(self, principal: Account) -> Standing:
        async with self.database.begin() as work:
            earnings = await earnings_of(work, principal)
        return Standing(earnings.balance, last_streak(earnings.streak_days))

    async def balance(self, principal: Account) -> int:
        """The points that the account has."""
        return (await self.standing(principal)).balance


@dataclass(frozen=True, slots=True)
class ConditionView:
    """What earns a theme, and how far the account is."""

    kind: ConditionKind
    target: int
    reached: int


@dataclass(frozen=True, slots=True)
class OfferedTheme:
    """A further theme, as an account sees it: with its price or its condition."""

    theme: Theme
    owned: bool
    price: int | None = None
    condition: ConditionView | None = None


@dataclass(frozen=True, slots=True)
class ThemesView:
    # The balance of the account.
    points: int
    themes: Sequence[OfferedTheme]


def bought_of(purchases: Sequence[ThemePurchase]) -> AbstractSet[Theme]:
    return {each.theme for each in purchases}


async def reached_of(work: UnitOfWork, principal: Account, earnings: Earnings) -> Reached:
    finishes = await work.pages.all_finishes(principal.id)
    return Reached(
        longest_streak(earnings.streak_days), books_finished(finishes), len(earnings.met)
    )


def offered(entry: Entry, bought: AbstractSet[Theme], reached: Reached) -> OfferedTheme:
    condition = entry.condition
    return OfferedTheme(
        entry.theme,
        is_owned(entry.theme, bought, reached),
        entry.price,
        None
        if condition is None
        else ConditionView(condition.kind, condition.target, condition.reached(reached)),
    )


def view_of(earnings: Earnings, reached: Reached) -> ThemesView:
    bought = bought_of(earnings.purchases)
    return ThemesView(
        earnings.balance, tuple(offered(each, bought, reached) for each in FURTHER_THEMES)
    )


async def owns(work: UnitOfWork, principal: Account, theme: Theme) -> bool:
    """Whether the account owns the theme. The reading is derived only for a theme to earn."""
    if theme in FREE_THEMES:
        return True
    bought = bought_of(await work.purchases.of_account(principal.id))
    if theme in bought:
        return True
    entry = entry_of(theme)
    if entry is None or entry.condition is None:
        return False
    reached = await reached_of(work, principal, await earnings_of(work, principal))
    return is_owned(theme, bought, reached)


@dataclass(frozen=True, slots=True)
class ThemeUseCases:
    """The themes of the account that is signed in, and of no other."""

    database: Database
    clock: Clock

    async def of_account(self, principal: Account) -> ThemesView:
        async with self.database.begin() as work:
            earnings = await earnings_of(work, principal)
            reached = await reached_of(work, principal, earnings)
        return view_of(earnings, reached)

    async def buy(
        self, principal: Account, theme: Theme, price: int
    ) -> ThemesView | Rejected[ThemePurchaseRejection]:
        """Buy the theme at the price that the person confirmed."""
        async with self.database.begin() as work:
            # Before every read, so a second purchase sees this one.
            await work.purchases.hold(principal.id)
            earnings = await earnings_of(work, principal)
            reached = await reached_of(work, principal, earnings)
            refusal = purchase_refusal(
                theme, price, bought_of(earnings.purchases), reached, earnings.balance
            )
            if refusal is not None:
                return Rejected(refusal)
            purchase = ThemePurchase(principal.id, theme, price, self.clock.now())
            await work.purchases.add(purchase)
        return view_of(replace(earnings, purchases=[*earnings.purchases, purchase]), reached)

    async def choose(
        self, principal: Account, theme: Theme | None
    ) -> Account | Rejected[ThemeRejection]:
        """Replace the theme of the account with one that it owns. None clears it."""
        async with self.database.begin() as work:
            if theme is not None and not await owns(work, principal, theme):
                return Rejected("theme_not_owned")
            await work.accounts.set_theme(principal.id, theme)
        return replace(principal, theme=theme)
