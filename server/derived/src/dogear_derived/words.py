"""Which unknown words are learned, which are asked again, and the collection of them.

Words with the same letters in the same book language are one word. A word
question counts as asked again where its reading session is not that of its word.
"""

from collections import defaultdict
from collections.abc import Mapping, Sequence
from collections.abc import Set as AbstractSet
from dataclasses import dataclass
from datetime import UTC, date, datetime, timedelta
from uuid import UUID

from dogear_derived.challenges import WORDS_ASKED
from dogear_domain.assessment import Explanation
from dogear_domain.identifiers import BookId, ReadingSessionId, UnknownWordId
from dogear_domain.language import Language
from dogear_domain.reading import Words, quote_start, word_key
from dogear_domain.words import (
    DAYS_BEFORE_ASKED_AGAIN,
    MOST_ASKED_AGAIN,
    Asking,
    RecordedWord,
)

type WordKey = tuple[str, Language]
# When a word became learned: the start of the reading session or the answer in the challenge
# that asked it, and the identifier of that one.
type Learned = tuple[datetime, UUID]


@dataclass(frozen=True, slots=True)
class CollectedWord:
    """One word of a reader, with each time that it was named, the newest first."""

    namings: Sequence[RecordedWord]
    learned: bool

    @property
    def newest(self) -> RecordedWord:
        return self.namings[0]


@dataclass(frozen=True, slots=True)
class CollectionWord:
    """One word of a reader as it is told, as it was named last, with one explanation."""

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


def collection_word(
    word: CollectedWord, explanations: Mapping[UnknownWordId, Explanation]
) -> CollectionWord:
    """The word with the newest explanation of a sentence, else the newest general one.

    `explanations` holds those of the namings of the word that have one.
    """
    newest = word.newest
    with_one = [naming for naming in word.namings if naming.id in explanations]
    of_sentence = (each for each in with_one if not explanations[each.id].is_general)
    explained = next(of_sentence, next(iter(with_one), None))
    if explained is None:
        return CollectionWord(newest.id, newest.text, newest.language, newest.book, word.learned)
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


def day_of(day: date | None, started_at: datetime) -> date:
    """The day of a reading session; for one without a day, the date of its start in UTC."""
    return started_at.astimezone(UTC).date() if day is None else day


def key_of(word: RecordedWord) -> WordKey:
    return word_key(word.text), word.language


def held_by(passage: Sequence[Words], text: str) -> bool:
    """Whether the words of the text follow each other in a part of the passage."""
    return quote_start(text, passage)[0]


def learned_at(
    words: Sequence[RecordedWord], askings: Sequence[Asking]
) -> Mapping[WordKey, Learned]:
    """For each learned word, the first time that asking it again got it right."""
    named = {word.id: word for word in words}
    found: dict[WordKey, Learned] = {}
    for asking in sorted(askings, key=lambda each: (each.started_at, each.session)):
        word = named.get(asking.word)
        if word is not None and asking.session != word.session and asking.right:
            _ = found.setdefault(key_of(word), (asking.started_at, asking.session))
    return found


def learned_of(
    words: Sequence[RecordedWord],
    learned: Mapping[WordKey, Learned],
    sessions: AbstractSet[ReadingSessionId],
) -> int:
    """How many of the words named in these reading sessions are learned, each word once."""
    return len({key_of(word) for word in words if word.session in sessions} & learned.keys())


def learned_up_to(
    learned: Mapping[WordKey, Learned],
    language: Language,
    session: ReadingSessionId,
    started_at: datetime,
) -> int | None:
    """The words of the language learned up to and including this reading session, or none."""
    number = sum(
        of == language and moment <= (started_at, session) for (_, of), moment in learned.items()
    )
    return number or None


def to_ask_again(
    words: Sequence[RecordedWord],
    askings: Sequence[Asking],
    language: Language,
    session: ReadingSessionId,
    day: date,
) -> Sequence[UnknownWordId]:
    """The named words whose questions this reading session asks again, the longest ago first.

    A word is due where no right answer to it followed the reading session that named it
    last, and a day or more passed since it was named or asked.
    """
    namings: defaultdict[str, list[RecordedWord]] = defaultdict(list)
    for word in words:
        if word.language == language:
            namings[word_key(word.text)].append(word)
    asked: defaultdict[UnknownWordId, list[Asking]] = defaultdict(list)
    for asking in askings:
        asked[asking.word].append(asking)
    due: list[tuple[date, datetime, UnknownWordId]] = []
    for named in namings.values():
        if any(word.session == session for word in named):
            continue
        newest_first = sorted(named, key=lambda each: (each.started_at, each.session), reverse=True)
        newest = newest_first[0]
        answered = [(word, asking) for word in named for asking in asked[word.id]]
        if any(
            asking.session != word.session
            and asking.right
            and asking.started_at > newest.started_at
            for word, asking in answered
        ):
            continue
        # The question of the newest naming that has one.
        with_question = next((word for word in newest_first if asked[word.id]), None)
        last = max(
            [
                day_of(newest.day, newest.started_at),
                *(day_of(asking.day, asking.started_at) for _, asking in answered),
            ]
        )
        if with_question is not None and day - last >= timedelta(days=DAYS_BEFORE_ASKED_AGAIN):
            due.append((last, newest.named_at, with_question.id))
    return [word for _, _, word in sorted(due)[:MOST_ASKED_AGAIN]]


def to_check(
    words: Sequence[RecordedWord], askings: Sequence[Asking], language: Language, day: date
) -> Sequence[UnknownWordId]:
    """The named words whose questions a check of earlier words asks, or none.

    A word is due a day or more after it was named or asked last, and has the question of a
    reading session that named it. Those not learned come first, then the longest ago.
    None where fewer words than a check takes are due.
    """
    learned = learned_at(words, askings)
    asked: defaultdict[UnknownWordId, list[Asking]] = defaultdict(list)
    for asking in askings:
        asked[asking.word].append(asking)
    namings: defaultdict[WordKey, list[RecordedWord]] = defaultdict(list)
    for word in words:
        if word.language == language:
            namings[key_of(word)].append(word)
    due: list[tuple[bool, date, datetime, UnknownWordId]] = []
    for key, named in namings.items():
        newest_first = sorted(named, key=lambda each: (each.started_at, each.session), reverse=True)
        newest = newest_first[0]
        with_question = next(
            (
                word
                for word in newest_first
                if any(asking.session == word.session for asking in asked[word.id])
            ),
            None,
        )
        last = max(
            [
                day_of(newest.day, newest.started_at),
                *(
                    day_of(asking.day, asking.started_at)
                    for word in named
                    for asking in asked[word.id]
                ),
            ]
        )
        if with_question is not None and day - last >= timedelta(days=DAYS_BEFORE_ASKED_AGAIN):
            due.append((key in learned, last, newest.named_at, with_question.id))
    if len(due) < WORDS_ASKED:
        return []
    return [word for *_, word in sorted(due)[:WORDS_ASKED]]


def collection(words: Sequence[RecordedWord], askings: Sequence[Asking]) -> Sequence[CollectedWord]:
    """Each word once, the one named last first. Words of one hand-in keep their order."""
    learned = learned_at(words, askings)
    found: defaultdict[WordKey, list[RecordedWord]] = defaultdict(list)
    for word in sorted(words, key=lambda each: each.named_at, reverse=True):
        found[key_of(word)].append(word)
    return [CollectedWord(namings, key in learned) for key, namings in found.items()]


def named_in(
    words: Sequence[RecordedWord], askings: Sequence[Asking], session: ReadingSessionId
) -> Sequence[CollectedWord]:
    """Each word that the reading session names, once, in the order of its hand-in.

    It holds the namings of that reading session only. Whether it is learned comes from all
    words and askings of the reader.
    """
    learned = learned_at(words, askings)
    found: defaultdict[WordKey, list[RecordedWord]] = defaultdict(list)
    for word in words:
        if word.session == session:
            found[key_of(word)].append(word)
    return [CollectedWord(namings, key in learned) for key, namings in found.items()]
