"""The unknown words of a reader: what is suggested to them, and their collection."""

from collections.abc import Sequence
from dataclasses import dataclass
from typing import Literal

from dogear_application import passages
from dogear_application.ports import Clock, Database, HardWordFinder, StoryRequest, UnitOfWork
from dogear_derived.tiers import ages_of, tier_of
from dogear_derived.words import CollectedWord, collection, held_by, learned_at
from dogear_domain.identifiers import AccountId, BookId, ReadingSessionId, UnknownWordId
from dogear_domain.language import Language
from dogear_domain.reading import Reading, Words, quoted_words, word_key
from dogear_domain.rejection import Rejected
from dogear_domain.words import MOST_SUGGESTED, RecordedWord, usable_word

# The words of the collection that one answer holds.
WORDS_A_PAGE = 100
# The most underlined words that one answer holds.
MOST_UNDERLINED_TOLD = 100


@dataclass(frozen=True, slots=True)
class Suggestions:
    underlined: Sequence[str] = ()
    suggested: Sequence[str] = ()


@dataclass(frozen=True, slots=True)
class CollectionWord:
    """One word of the collection, as it was named last, with its newest explanation."""

    id: UnknownWordId
    text: str
    language: Language
    # The book of the explanation, else of the newest naming.
    book: BookId
    learned: bool
    explanation: str | None = None
    # None without an explanation and for a general one.
    quote: str | None = None
    page: int | None = None


@dataclass(frozen=True, slots=True)
class CollectionPage:
    words: Sequence[CollectionWord]
    total: int
    learned: int


@dataclass(frozen=True, slots=True)
class Asked:
    """What the finder of hard words is asked, and what its answer is held against."""

    story: StoryRequest
    youngest: int
    oldest: int | None
    underlined: Sequence[str]
    learned: frozenset[str]


def once_each(words: Sequence[str]) -> dict[str, str]:
    """The usable words by their key, the first of each."""
    found: dict[str, str] = {}
    for each in words:
        word = usable_word(each)
        if word is not None:
            _ = found.setdefault(word_key(word), word)
    return found


@dataclass(frozen=True, slots=True)
class WordUseCases:
    database: Database
    finder: HardWordFinder
    clock: Clock

    async def suggestions(
        self, reader: AccountId, session_id: ReadingSessionId
    ) -> Suggestions | Rejected[Literal["reading_session_unknown"]]:
        """The underlined words of a reading session, and the hard words of its passage.

        No unit of work is open while the finder is asked.
        """
        async with self.database.begin() as work:
            session = await work.reading_sessions.read(session_id)
            if session is None or session.reader != reader:
                return Rejected("reading_session_unknown")
            if isinstance(session, Reading) or "vocabulary" not in session.goals:
                return Suggestions()
            asked = await self._asked(work, reader, session_id)
        if asked is None:
            return Suggestions()
        found = await self.finder.find(
            asked.story.language, asked.story.parts, asked.youngest, asked.oldest
        )
        if isinstance(found, Rejected):
            return Suggestions(asked.underlined, [])
        passage: list[Words] = [
            [(word, None) for word in quoted_words(part)] for part in asked.story.parts
        ]
        left_out = asked.learned | {word_key(word) for word in asked.underlined}
        hard = [
            word
            for key, word in once_each(found).items()
            if key not in left_out and held_by(passage, word)
        ]
        return Suggestions(asked.underlined, hard[:MOST_SUGGESTED])

    async def _asked(
        self, work: UnitOfWork, reader: AccountId, session_id: ReadingSessionId
    ) -> Asked | None:
        """What to ask about a reading session, or None where no page of it has text."""
        story = await passages.material(work, session_id)
        account = await work.accounts.account(reader)
        if account is None:
            raise LookupError(f"reading session {session_id} names no stored account")
        if story is None or not any(part.strip() for part in story.request.parts):
            return None
        scans = await work.pages.of_sessions([session_id])
        underlined = once_each([word for scan in scans for word in scan.underlined])
        learned = learned_at(
            await work.unknown_words.of_reader(reader), await work.unknown_words.askings(reader)
        )
        youngest, oldest = ages_of(tier_of(account, self.clock.now().date()))
        return Asked(
            story=story.request,
            youngest=youngest,
            oldest=oldest,
            underlined=list(underlined.values())[:MOST_UNDERLINED_TOLD],
            learned=frozenset(
                key for key, language in learned if language == story.request.language
            ),
        )

    async def collection(self, reader: AccountId, page: int = 1) -> CollectionPage:
        """Each word of the account once, the one named last first. Pages count from 1."""
        if page < 1:
            raise ValueError("a page of the collection counts from 1")
        async with self.database.begin() as work:
            found = collection(
                await work.unknown_words.of_reader(reader),
                await work.unknown_words.askings(reader),
            )
            shown = found[(page - 1) * WORDS_A_PAGE : page * WORDS_A_PAGE]
            words = await self._explained(work, shown)
        return CollectionPage(words, total=len(found), learned=sum(word.learned for word in found))

    async def _explained(
        self, work: UnitOfWork, shown: Sequence[CollectedWord]
    ) -> tuple[CollectionWord, ...]:
        explanations = await work.unknown_words.explanations(
            [naming.id for word in shown for naming in word.namings]
        )

        def told(word: CollectedWord) -> CollectionWord:
            newest: RecordedWord = word.newest
            # The newest explanation of a sentence, else the newest general one.
            with_one = [naming for naming in word.namings if naming.id in explanations]
            of_sentence = (each for each in with_one if not explanations[each.id].is_general)
            explained = next(of_sentence, next(iter(with_one), None))
            found = CollectionWord(
                newest.id, newest.text, newest.language, newest.book, word.learned
            )
            if explained is None:
                return found
            explanation = explanations[explained.id]
            return CollectionWord(
                newest.id,
                newest.text,
                newest.language,
                explained.book,
                word.learned,
                explanation.text,
                None if explanation.is_general else explanation.quote,
                explanation.page,
            )

        return tuple(told(word) for word in shown)
