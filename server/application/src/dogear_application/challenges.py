"""The challenges of a reader: the offer, what they answer, and how far they are."""

from collections.abc import Mapping, Sequence
from dataclasses import dataclass, field
from datetime import UTC, date, datetime, timedelta
from typing import Literal

from dogear_application.ports import (
    AskedWord,
    ChallengeQuestion,
    Clock,
    Database,
    Identifiers,
    StoredChallenge,
    UnitOfWork,
)
from dogear_application.quiz import QuestionState, ReaderHistory, history_of
from dogear_derived.challenges import (
    CHALLENGES,
    Attempt,
    Numbers,
    SoFar,
    State,
    answered_of,
    chosen,
    entry_of,
    last_day,
    may_be_due,
    may_stand,
    progress_of,
    reads_long_enough,
    standing,
)
from dogear_derived.reading import since_last_finish
from dogear_derived.words import to_check
from dogear_domain.accounts import Account
from dogear_domain.assessment import Question, answer_question, asked_again
from dogear_domain.challenges import (
    ChallengeAnswer,
    ChallengeChoice,
    ChallengeKind,
    ChallengeOffer,
    acceptance,
    answer_challenge,
)
from dogear_domain.identifiers import (
    ChallengeId,
    QuestionId,
    ReadingSessionId,
    UnknownWordId,
)
from dogear_domain.rejection import Rejected

# No time zone moves a date further than this from the date in UTC.
FURTHEST_DAY_OF_A_DEVICE = timedelta(days=1)

type AnswerRejection = Literal["challenge_unknown", "challenge_answered", "challenge_replaced"]
type QuestionRejection = Literal["challenge_unknown", "question_unknown", "question_answered"]


@dataclass(frozen=True, slots=True)
class ChallengeView:
    """A challenge that a reader is told of."""

    offer: ChallengeOffer
    state: State
    points: int
    # The last day of the offer while it is offered, else that of its run.
    last_day: date
    # None while no fact gives one.
    progress: int | None = None
    # Of a check of words that was accepted.
    questions: Sequence[QuestionState] = ()
    words: Mapping[UnknownWordId, AskedWord] = field(default_factory=dict[UnknownWordId, AskedWord])


def near(day: date, moment: datetime) -> bool:
    """Whether a device can have this date at this moment."""
    return abs(day - moment.astimezone(UTC).date()) <= FURTHEST_DAY_OF_A_DEVICE


async def told(
    work: UnitOfWork,
    account: Account,
    stored: StoredChallenge,
    day: date,
    history: ReaderHistory | None = None,
) -> ChallengeView | None:
    """What the account is told of its challenge on a day.

    The history is loaded here where it is needed and not given.
    """
    offer, answers = stored.offer, stored.answers
    if not may_stand(offer, answers, day):
        return None
    if offer.book is not None and not await work.books.is_seen(
        offer.book, account.id, every_book=False
    ):
        return None
    points = entry_of(offer.kind).points
    until = last_day(offer, answers)
    if acceptance(answers) is None:
        state = standing(offer, answers, met=False, day=day)
        return None if state is None else ChallengeView(offer, state, points, until)
    questions: Sequence[ChallengeQuestion] = ()
    reads = ()
    if offer.kind == "earlier_words":
        questions = (await work.challenges.questions_of([offer.id])).get(offer.id, ())
    else:
        history = history or await history_of(work, account)
        await history.prepare(work, history.sessions)
        reads = await history.reads(work, history.sessions)
    answered = answered_of([(each.question, each.answer) for each in questions])
    progress = progress_of(Attempt(offer, answers, answered), reads)
    value = None if progress is None else progress[0]
    met = value is not None and value >= offer.target
    state = standing(offer, answers, met=met, day=day)
    if state is None:
        return None
    asked = [each.question.word for each in questions if each.question.word is not None]
    return ChallengeView(
        offer,
        state,
        points,
        until,
        value,
        [
            QuestionState(each.question, None if each.answer is None else each.answer.option)
            for each in questions
        ],
        await work.unknown_words.named(asked) if asked else {},
    )


@dataclass(frozen=True, slots=True)
class ChallengeUseCases:
    database: Database
    clock: Clock
    identifiers: Identifiers

    async def of_day(self, principal: Account, day: date) -> ChallengeView | None:
        """The challenge of a day of the reader's device, made where one is due.

        A day that no device can have makes no offer, and counts as that of the core server.
        """
        now = self.clock.now()
        usable = near(day, now)
        if not usable:
            day = now.astimezone(UTC).date()
        async with self.database.begin() as work:
            newest = await work.challenges.newest(principal.id)
            history = None
            if usable and may_be_due(
                principal.id,
                day,
                None if newest is None else newest.offer,
                () if newest is None else newest.answers,
            ):
                history = await history_of(work, principal)
                offered = await self.offer(work, principal, history, day, newest)
                if offered is not None:
                    newest = offered
            if newest is None:
                return None
            return await told(work, principal, newest, day, history)

    async def offer(
        self,
        work: UnitOfWork,
        account: Account,
        history: ReaderHistory,
        day: date,
        last: StoredChallenge | None,
    ) -> StoredChallenge | None:
        """Make the offer of the day, or None where no challenge can be asked.

        Where another unit of work made one for this day, that one is returned.
        """
        first = min((each.day for each in history.sessions if each.day is not None), default=None)
        if not reads_long_enough(day, first):
            return None
        reading, questions = await self.so_far(work, account, history, day)
        candidates: dict[ChallengeKind, Numbers] = {}
        for entry in CHALLENGES:
            if entry.goal is None or entry.goal in account.goals:
                numbers = entry.numbers(reading)
                if numbers is not None:
                    candidates[entry.kind] = numbers
        kind = chosen(account.id, day, list(candidates), None if last is None else last.offer.kind)
        if kind is None:
            return None
        numbers = candidates[kind]
        offer = ChallengeOffer(
            id=ChallengeId(self.identifiers.new()),
            account=account.id,
            kind=kind,
            offered_at=self.clock.now(),
            offered_on=day,
            target=numbers.target,
            usual=numbers.usual,
            book=numbers.book,
        )
        asked = [
            asked_again(questions[word], QuestionId(self.identifiers.new()))
            for word in numbers.words
        ]
        if not await work.challenges.add(offer, asked):
            return await work.challenges.newest(account.id)
        return StoredChallenge(offer)

    async def so_far(
        self, work: UnitOfWork, account: Account, history: ReaderHistory, day: date
    ) -> tuple[SoFar, Mapping[UnknownWordId, Question]]:
        """What the numbers of a challenge come from, and the questions of the words of a check."""
        await history.prepare(work, history.sessions)
        reads = await history.reads(work, history.sessions)
        last = max(history.sessions, key=lambda each: (each.stopped_at, each.id), default=None)
        since: Sequence[ReadingSessionId] = ()
        words: Sequence[UnknownWordId] = ()
        questions: Mapping[UnknownWordId, Question] = {}
        if last is not None:
            finished = await work.pages.all_finishes(account.id)
            since = [each.id for each in since_last_finish(history.sessions, finished, last.book)]
            if "vocabulary" in account.goals:
                due = to_check(
                    await work.unknown_words.of_reader(account.id),
                    await work.unknown_words.askings(account.id),
                    history.languages[last.book],
                    day,
                )
                questions = await work.unknown_words.questions_of(due)
                words = [word for word in due if word in questions]
        book = None if last is None or not since else last.book
        # In a book of another account the reader starts nothing, so it is asked no speed.
        if book is not None and not await work.books.is_seen(book, account.id, every_book=False):
            book = None
        return SoFar(day, reads, book, frozenset(since), words), questions

    async def answer(
        self,
        principal: Account,
        challenge: ChallengeId,
        choice: ChallengeChoice,
        answered_at: datetime,
    ) -> ChallengeView | Rejected[AnswerRejection] | None:
        """Accept, postpone or skip a challenge of the account."""
        now = self.clock.now()
        if not near(answered_at.date(), now):
            answered_at = now.astimezone(UTC)
        new = ChallengeAnswer(choice, answered_at, answered_at.date())
        async with self.database.begin() as work:
            stored = await work.challenges.get(challenge)
            if stored is None or stored.offer.account != principal.id:
                return Rejected("challenge_unknown")
            newest = await work.challenges.newest(principal.id)
            replaced = newest is not None and newest.offer.id != challenge
            answers = answer_challenge(stored.answers, new, replaced=replaced)
            if isinstance(answers, Rejected):
                return answers
            if len(answers) > len(stored.answers):
                await work.challenges.add_answer(challenge, new)
            return await told(work, principal, StoredChallenge(stored.offer, answers), new.day)

    async def answer_question(
        self, principal: Account, challenge: ChallengeId, question: QuestionId, option: int
    ) -> ChallengeView | Rejected[QuestionRejection] | None:
        """Answer one question of an accepted challenge of the account, also after its run."""
        now = self.clock.now()
        async with self.database.begin() as work:
            stored = await work.challenges.get(challenge)
            if stored is None or stored.offer.account != principal.id:
                return Rejected("challenge_unknown")
            if acceptance(stored.answers) is None:
                return Rejected("question_unknown")
            questions = (await work.challenges.questions_of([challenge])).get(challenge, ())
            asked = next((each for each in questions if each.question.id == question), None)
            if asked is None:
                return Rejected("question_unknown")
            answer = answer_question(asked.question, asked.answer, option, now)
            if isinstance(answer, Rejected):
                return answer
            if asked.answer is None:
                await work.challenges.add_question_answer(answer)
            # A check that is answered after its run is told once more, with the answer.
            day = min(now.astimezone(UTC).date(), last_day(stored.offer, stored.answers))
            return await told(work, principal, stored, day)
