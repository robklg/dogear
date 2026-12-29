"""In-memory fakes of the ports, for tests.

The contract suite in ``server/adapters/tests/contract`` runs against these
fakes and against the PostgreSQL adapters, so a test that passes on a fake
describes what the real adapter does.
"""

import re
from collections.abc import AsyncGenerator, Awaitable, Callable, Mapping, Sequence
from collections.abc import Set as AbstractSet
from contextlib import asynccontextmanager
from dataclasses import dataclass, field, replace
from datetime import UTC, datetime, timedelta
from typing import Literal, override
from uuid import UUID

from dogear_application.ports import (
    Accounts,
    Ages,
    AskedWord,
    AssessmentRequest,
    Assessments,
    Assessor,
    AssessorRejection,
    Books,
    Candidate,
    CandidatePage,
    Catalogue,
    CatalogueRejection,
    ChallengeQuestion,
    Challenges,
    CheckedBreak,
    Clock,
    CoverRejection,
    Credential,
    Database,
    Dictionary,
    DictionaryEntries,
    DictionaryEntry,
    DictionaryRejection,
    Forgotten,
    HardWordFinder,
    HardWordRejection,
    Identifiers,
    Judgement,
    KeptAnswer,
    KeptOfSession,
    KeptPhoto,
    KeptRecords,
    ListedPhoto,
    PageBreakChecker,
    PageBreakRejection,
    PageBreaks,
    PageReader,
    PageReaderRejection,
    Pages,
    PasswordHash,
    PasswordHasher,
    PendingAssessment,
    PendingStoryNotes,
    Purchases,
    RawAnswer,
    RawAnswerModels,
    ReadingSessions,
    ReadPages,
    Recogniser,
    RecogniserRejection,
    Reteller,
    RetellerRejection,
    Retellings,
    SignInToken,
    StoredChallenge,
    StoryNotes,
    StoryNoteWriter,
    StoryRequest,
    StoryWriterRejection,
    TokenDigest,
    Tokens,
    UnderlineFinder,
    UnderlineRejection,
    UnitOfWork,
    UnknownWords,
    WithRawAnswers,
    WrittenNotes,
)
from dogear_domain.accounts import Account, AccountName, BirthDate, Theme, ThemePurchase, Tier
from dogear_domain.assessment import (
    Answer,
    Assessment,
    Explanation,
    Finding,
    Question,
    QuestionDraft,
    WordDraft,
)
from dogear_domain.books import (
    Book,
    Cover,
    Recognition,
    RecognitionRejection,
    Search,
    SearchText,
)
from dogear_domain.challenges import ChallengeAnswer, ChallengeOffer
from dogear_domain.identifiers import (
    AccountId,
    BookId,
    ChallengeId,
    QuestionId,
    ReadingSessionId,
    ScanId,
    UnknownWordId,
)
from dogear_domain.language import Language
from dogear_domain.photo import Photo
from dogear_domain.reading import (
    AwaitingSummary,
    CharacterNote,
    Completed,
    CompletedWithoutSummary,
    EventNote,
    FinishedBook,
    HandedInReadingSession,
    NoteContent,
    PageBreak,
    PageText,
    Reading,
    ReadingSession,
    Retelling,
    Scan,
    StatedReadingTime,
    StoryNoteSet,
    UnfinishedReadingSession,
    holds,
    last_stop_of,
)
from dogear_domain.rejection import Rejected
from dogear_domain.skills import Skill
from dogear_domain.words import Asking, NamedWords, RecordedWord, UnknownWord


@dataclass(slots=True)
class FixedClock(Clock):
    moment: datetime

    @override
    def now(self) -> datetime:
        return self.moment

    def advance(self, by: timedelta) -> None:
        self.moment += by


@dataclass(slots=True)
class SequentialIdentifiers(Identifiers):
    last: int = 0

    @override
    def new(self) -> UUID:
        self.last += 1
        return UUID(int=self.last)


@dataclass(slots=True)
class SequentialTokens(Tokens):
    last: int = 0

    @override
    def new(self) -> SignInToken:
        self.last += 1
        return SignInToken(f"token-{self.last}")


class PlainHasher(PasswordHasher):
    """Keeps the password readable. For tests only."""

    @override
    async def hash(self, password: str) -> PasswordHash:
        return PasswordHash(f"plain:{password}")

    @override
    async def verify(self, password: str, password_hash: PasswordHash) -> bool:
        return password_hash == f"plain:{password}"


def scripted_judgement(request: AssessmentRequest) -> Judgement:
    """The questions that are asked, quoting the passage, each with its right option first."""
    quote = " ".join(request.story.parts[0].split()[:4])
    findings = [Finding("missing", "What was left out.", "", quote)] * 3
    options = ("right", "wrong", "also wrong")
    words = [
        WordDraft(
            word,
            f"What {word} means.",
            QuestionDraft(
                f"What does {word} mean here?",
                options,
                0,
                sentence_with(request.story.parts, word),
                kind="word",
            ),
        )
        for word in request.words
    ]
    general = [
        WordDraft(
            word,
            f"What {word} usually means.",
            QuestionDraft(f"What does {word} mean?", options, 0, "", kind="word"),
        )
        for word in request.general_words
    ]
    questions = [
        QuestionDraft(f"Question {number}?", options, 0, quote)
        for number in range(1, request.basic_questions + 1)
    ] + [
        QuestionDraft(f"Why {number}?", options, 0, quote, kind="inferential")
        for number in range(1, request.inferential_questions + 1)
    ]
    return Judgement(
        findings,
        questions,
        model="scripted",
        rubric="scripted-1",
        words=words,
        general_words=general,
    )


def sentence_with(parts: Sequence[str], word: str) -> str:
    """The sentence of the passage that holds the word."""
    sentences = [each for part in parts for each in re.split(r"(?<=[.!?])\s+", part)]
    return next((each for each in sentences if holds(each, word)), "")


@dataclass(slots=True)
class ScriptedAssessor(Assessor):
    """Gives the scripted answers in order, and a fixed answer once they run out."""

    answers: list[Judgement | Rejected[AssessorRejection]] = field(default_factory=list)
    assessed: list[AssessmentRequest] = field(default_factory=list)

    @override
    async def assess(self, request: AssessmentRequest) -> Judgement | Rejected[AssessorRejection]:
        self.assessed.append(request)
        if self.answers:
            return self.answers.pop(0)
        return scripted_judgement(request)


@dataclass(slots=True)
class ScriptedHardWordFinder(HardWordFinder):
    """Gives the scripted words and records what it was asked."""

    answer: Sequence[str] | Rejected[HardWordRejection] = ()
    asked: list[tuple[Language, Sequence[str], int, int | None]] = field(default_factory=list)

    @override
    async def find(
        self, language: Language, parts: Sequence[str], youngest: int, oldest: int | None
    ) -> Sequence[str] | Rejected[HardWordRejection]:
        self.asked.append((language, list(parts), youngest, oldest))
        return self.answer


@dataclass(slots=True)
class ScriptedUnderlineFinder(UnderlineFinder):
    """Gives the scripted words and records each photo that it was asked."""

    answer: Sequence[str] | Rejected[UnderlineRejection] = ()
    photos: list[Photo] = field(default_factory=list)
    # Called at each question, so that a test sees and changes what holds during it.
    observe: Callable[[], Awaitable[None]] | None = None

    @override
    async def find(self, photo: Photo) -> Sequence[str] | Rejected[UnderlineRejection]:
        self.photos.append(photo)
        if self.observe is not None:
            await self.observe()
        return self.answer


@dataclass(slots=True)
class ScriptedCatalogue(Catalogue):
    """Gives the scripted candidates and covers. A cover that is not scripted is unknown."""

    candidates: Sequence[Candidate] | Rejected[CatalogueRejection] = ()
    covers: dict[str, Cover | Rejected[CoverRejection]] = field(default_factory=dict)
    more: bool = False
    searched: list[Search] = field(default_factory=list)
    asked_covers: list[str] = field(default_factory=list)

    @override
    async def search(self, search: Search) -> CandidatePage | Rejected[CatalogueRejection]:
        self.searched.append(search)
        if isinstance(self.candidates, Rejected):
            return self.candidates
        return CandidatePage(self.candidates, self.more)

    @override
    async def cover(self, cover_id: str) -> Cover | Rejected[CoverRejection]:
        self.asked_covers.append(cover_id)
        return self.covers.get(cover_id, Rejected("book_cover_unknown"))


@dataclass(slots=True)
class ScriptedRecogniser(Recogniser):
    """Gives the scripted answer and records what it was asked."""

    answer: Recognition | Rejected[RecogniserRejection | RecognitionRejection] = field(
        default_factory=lambda: Rejected("book_recognition_unavailable")
    )
    photos: list[Photo] = field(default_factory=list)
    texts: list[SearchText] = field(default_factory=list)

    @override
    async def read_photo(
        self, photo: Photo
    ) -> Recognition | Rejected[RecogniserRejection | RecognitionRejection]:
        self.photos.append(photo)
        return self.answer

    @override
    async def read_text(
        self, text: SearchText
    ) -> Recognition | Rejected[RecogniserRejection | RecognitionRejection]:
        self.texts.append(text)
        return self.answer


@dataclass(slots=True)
class ScriptedPageReader(PageReader):
    """Gives the scripted answer and records the language of each photo that it was asked."""

    answer: ReadPages | Rejected[PageReaderRejection] = field(
        default_factory=lambda: Rejected("page_reading_unavailable")
    )
    read_in: list[Language] = field(default_factory=list)
    # Called at each question, so that a test sees what holds at that moment.
    observe: Callable[[], None] | None = None

    @override
    async def read(
        self, photo: Photo, language: Language
    ) -> ReadPages | Rejected[PageReaderRejection]:
        self.read_in.append(language)
        if self.observe is not None:
            self.observe()
        return self.answer


@dataclass(slots=True)
class ScriptedPageBreakChecker(PageBreakChecker):
    """Gives the scripted answer for two texts, else "unclear", and records what it was asked."""

    answers: dict[tuple[str, str], CheckedBreak | Rejected[PageBreakRejection]] = field(
        default_factory=dict
    )
    asked: list[tuple[str, str]] = field(default_factory=list)
    # Called at each question, so that a test sees and changes what holds during it.
    observe: Callable[[], Awaitable[None]] | None = None

    @override
    async def check(
        self, language: Language, first: PageText, second: PageText
    ) -> CheckedBreak | Rejected[PageBreakRejection]:
        self.asked.append((first, second))
        if self.observe is not None:
            await self.observe()
        unclear = CheckedBreak(answer="unclear", model="scripted", instructions="scripted-1")
        return self.answers.get((first, second), unclear)


@dataclass(slots=True)
class ScriptedStoryNoteWriter(StoryNoteWriter):
    """Gives the scripted answers in order, and a note of the first words once they run out."""

    answers: list[WrittenNotes | Rejected[StoryWriterRejection]] = field(default_factory=list)
    asked: list[StoryRequest] = field(default_factory=list)
    # Called at each question, so that a test changes what holds during it.
    observe: Callable[[], Awaitable[None]] | None = None

    @override
    async def write(self, request: StoryRequest) -> WrittenNotes | Rejected[StoryWriterRejection]:
        self.asked.append(request)
        if self.observe is not None:
            await self.observe()
        if self.answers:
            return self.answers.pop(0)
        quote = " ".join(request.parts[0].split()[:3])
        note = EventNote(what="Something happens", why="", quote=quote)
        return WrittenNotes(notes=[note], model="scripted", instructions="scripted-1")


@dataclass(slots=True)
class ScriptedReteller(Reteller):
    """Gives the scripted answers in order, and a fixed text once they run out."""

    answers: list[Retelling | Rejected[RetellerRejection]] = field(default_factory=list)
    asked: list[tuple[Language, Sequence[NoteContent]]] = field(default_factory=list)
    # The ages of each question, in the order of `asked`.
    ages: list[Ages | None] = field(default_factory=list)
    # Called at each question, so that a test changes what holds during it.
    observe: Callable[[], Awaitable[None]] | None = None

    @override
    async def retell(
        self, language: Language, notes: Sequence[NoteContent], ages: Ages | None = None
    ) -> Retelling | Rejected[RetellerRejection]:
        self.asked.append((language, list(notes)))
        self.ages.append(ages)
        if self.observe is not None:
            await self.observe()
        if self.answers:
            return self.answers.pop(0)
        return Retelling(language, f"A retelling in {language}.", "scripted", "scripted-1")


@dataclass(frozen=True, slots=True)
class Due:
    at: datetime
    attempts: int
    language: Language | None = None


@dataclass(frozen=True, slots=True)
class DueNotes:
    at: datetime
    attempts: int
    change: UUID


@dataclass(slots=True)
class State:
    credentials: dict[AccountId, Credential] = field(default_factory=dict)
    sign_ins: dict[TokenDigest, tuple[AccountId, datetime]] = field(default_factory=dict)
    books: dict[BookId, Book] = field(default_factory=dict)
    covers: dict[BookId, Cover] = field(default_factory=dict)
    owners: set[tuple[BookId, AccountId]] = field(default_factory=set)
    sessions: dict[ReadingSessionId, ReadingSession] = field(default_factory=dict)
    discarded: set[ReadingSessionId] = field(default_factory=set)
    reading_times: dict[ReadingSessionId, StatedReadingTime] = field(default_factory=dict)
    pending: dict[ReadingSessionId, Due] = field(default_factory=dict)
    assessments: dict[ReadingSessionId, Assessment] = field(default_factory=dict)
    answers: dict[QuestionId, Answer] = field(default_factory=dict)
    scans: dict[ScanId, Scan] = field(default_factory=dict)
    finished: set[FinishedBook] = field(default_factory=set)
    page_breaks: dict[ReadingSessionId, tuple[PageBreak, ...]] = field(default_factory=dict)
    pending_notes: dict[ReadingSessionId, DueNotes] = field(default_factory=dict)
    story_notes: dict[ReadingSessionId, StoryNoteSet] = field(default_factory=dict)
    retellings: dict[tuple[ReadingSessionId, Language], Retelling] = field(default_factory=dict)
    named: dict[ReadingSessionId, NamedWords] = field(default_factory=dict)
    explanations: dict[UnknownWordId, Explanation] = field(default_factory=dict)
    offers: dict[ChallengeId, ChallengeOffer] = field(default_factory=dict)
    challenge_answers: dict[ChallengeId, tuple[ChallengeAnswer, ...]] = field(default_factory=dict)
    challenge_questions: dict[ChallengeId, tuple[Question, ...]] = field(default_factory=dict)
    challenge_question_answers: dict[QuestionId, Answer] = field(default_factory=dict)
    purchases: dict[tuple[AccountId, Theme], ThemePurchase] = field(default_factory=dict)
    kept_photos: dict[ScanId, KeptPhoto] = field(default_factory=dict)
    raw_answers: dict[UUID, KeptAnswer] = field(default_factory=dict)
    # By the dictionary, the language and the word, with the moment of the lookup.
    dictionary_entries: dict[tuple[str, Language, str], tuple[DictionaryEntry | None, datetime]] = (
        field(default_factory=dict)
    )
    # The reading sessions that this unit of work held. The next one starts with none.
    held: list[ReadingSessionId] = field(default_factory=list)

    def copy(self) -> State:
        return State(
            credentials=dict(self.credentials),
            sign_ins=dict(self.sign_ins),
            books=dict(self.books),
            covers=dict(self.covers),
            owners=set(self.owners),
            sessions=dict(self.sessions),
            discarded=set(self.discarded),
            reading_times=dict(self.reading_times),
            pending=dict(self.pending),
            assessments=dict(self.assessments),
            answers=dict(self.answers),
            scans=dict(self.scans),
            finished=set(self.finished),
            page_breaks=dict(self.page_breaks),
            pending_notes=dict(self.pending_notes),
            story_notes=dict(self.story_notes),
            retellings=dict(self.retellings),
            named=dict(self.named),
            explanations=dict(self.explanations),
            offers=dict(self.offers),
            challenge_answers=dict(self.challenge_answers),
            challenge_questions=dict(self.challenge_questions),
            challenge_question_answers=dict(self.challenge_question_answers),
            purchases=dict(self.purchases),
            kept_photos=dict(self.kept_photos),
            raw_answers=dict(self.raw_answers),
            dictionary_entries=dict(self.dictionary_entries),
        )

    def forget_notes(self, session: ReadingSessionId) -> None:
        """Remove the story notes of a reading session, with their retellings."""
        _ = self.story_notes.pop(session, None)
        for key in [key for key in self.retellings if key[0] == session]:
            del self.retellings[key]


@dataclass(frozen=True, slots=True)
class MemoryAccounts(Accounts):
    state: State

    @override
    async def add(self, account: Account, password_hash: PasswordHash) -> bool:
        if await self.credential_by_name(account.name) is not None:
            return False
        self.state.credentials[account.id] = Credential(account, password_hash)
        return True

    @override
    async def credential_by_name(self, name: AccountName) -> Credential | None:
        for credential in self.state.credentials.values():
            if credential.account.name.lower() == name.lower():
                return credential
        return None

    @override
    async def record_sign_in(
        self, digest: TokenDigest, account: AccountId, expires_at: datetime
    ) -> None:
        self.state.sign_ins[digest] = (account, expires_at)

    @override
    async def account_by_sign_in(self, digest: TokenDigest, at: datetime) -> Account | None:
        sign_in = self.state.sign_ins.get(digest)
        if sign_in is None or sign_in[1] <= at:
            return None
        return self.state.credentials[sign_in[0]].account

    @override
    async def end_sign_in(self, digest: TokenDigest) -> None:
        _ = self.state.sign_ins.pop(digest, None)

    @override
    async def set_book_languages(self, account: AccountId, languages: tuple[Language, ...]) -> None:
        credential = self.state.credentials[account]
        self.state.credentials[account] = replace(
            credential, account=replace(credential.account, book_languages=languages)
        )

    @override
    async def set_app_language(self, account: AccountId, language: Language | None) -> None:
        credential = self.state.credentials[account]
        changed = replace(credential.account, app_language=language)
        self.state.credentials[account] = replace(credential, account=changed)

    @override
    async def set_tier(
        self, account: AccountId, birth_date: BirthDate | None, given_tier: Tier | None
    ) -> None:
        credential = self.state.credentials[account]
        changed = replace(credential.account, birth_date=birth_date, given_tier=given_tier)
        self.state.credentials[account] = replace(credential, account=changed)

    @override
    async def set_goals(self, account: AccountId, goals: tuple[Skill, ...]) -> None:
        credential = self.state.credentials[account]
        changed = replace(credential.account, goals=goals)
        self.state.credentials[account] = replace(credential, account=changed)

    @override
    async def set_theme(self, account: AccountId, theme: Theme | None) -> None:
        credential = self.state.credentials[account]
        changed = replace(credential.account, theme=theme)
        self.state.credentials[account] = replace(credential, account=changed)

    @override
    async def account(self, account: AccountId) -> Account | None:
        credential = self.state.credentials.get(account)
        return None if credential is None else credential.account

    @override
    async def household(self) -> tuple[Account, ...]:
        accounts = (credential.account for credential in self.state.credentials.values())
        return tuple(sorted(accounts, key=lambda account: (account.name.lower(), account.id)))


@dataclass(frozen=True, slots=True)
class MemoryBooks(Books):
    state: State

    @override
    async def add(
        self, book: Book, at: datetime, owner: AccountId, cover: Cover | None = None
    ) -> None:
        self.state.books[book.id] = replace(book, has_cover=cover is not None)
        self.state.owners.add((book.id, owner))
        if cover is not None:
            self.state.covers[book.id] = cover

    @override
    async def get(self, book_id: BookId) -> Book | None:
        return self.state.books.get(book_id)

    @override
    async def list_all(self) -> Sequence[Book]:
        return list(self.state.books.values())

    @override
    async def list_of(self, account: AccountId) -> Sequence[Book]:
        return [
            book for book in self.state.books.values() if (book.id, account) in self.state.owners
        ]

    @override
    async def is_seen(self, book_id: BookId, account: AccountId, *, every_book: bool) -> bool:
        return book_id in self.state.books and (
            every_book or (book_id, account) in self.state.owners
        )

    @override
    async def owners(self) -> Mapping[BookId, AbstractSet[AccountId]]:
        found: dict[BookId, set[AccountId]] = {}
        for book, account in self.state.owners:
            found.setdefault(book, set()).add(account)
        return found

    @override
    async def cover(self, book_id: BookId) -> Cover | None:
        return self.state.covers.get(book_id)

    @override
    async def hold(self, book_id: BookId) -> None:
        """One unit of work runs at a time in a test, so there is nothing to hold."""

    @override
    async def unlink(self, book_id: BookId, account: AccountId) -> None:
        self.state.owners.discard((book_id, account))

    @override
    async def has_owner(self, book_id: BookId) -> bool:
        return any(book == book_id for book, _ in self.state.owners)

    @override
    async def remove(self, book_id: BookId) -> None:
        self.state.owners = {each for each in self.state.owners if each[0] != book_id}
        _ = self.state.covers.pop(book_id, None)
        _ = self.state.books.pop(book_id, None)


@dataclass(frozen=True, slots=True)
class MemoryReadingSessions(ReadingSessions):
    state: State

    @override
    async def add(self, session: Reading) -> bool:
        if session.id in self.state.sessions:
            return False
        self.state.sessions[session.id] = session
        return True

    @override
    async def get(self, session_id: ReadingSessionId) -> ReadingSession | None:
        if session_id in self.state.sessions and session_id not in self.state.held:
            self.state.held.append(session_id)
        return self.state.sessions.get(session_id)

    @override
    async def read(self, session_id: ReadingSessionId) -> ReadingSession | None:
        return self.state.sessions.get(session_id)

    @override
    async def record_stop(self, session: AwaitingSummary) -> None:
        self.state.sessions[session.id] = session

    @override
    async def record_timer(self, session: Reading | AwaitingSummary) -> None:
        self.state.sessions[session.id] = session

    @override
    async def record_summary(self, session: Completed) -> None:
        self.state.sessions[session.id] = session

    @override
    async def record_completion(self, session: CompletedWithoutSummary) -> None:
        self.state.sessions[session.id] = session

    @override
    async def unfinished(self, reader: AccountId) -> Sequence[UnfinishedReadingSession]:
        found = [
            session
            for session in self.state.sessions.values()
            if session.reader == reader and isinstance(session, Reading | AwaitingSummary)
        ]
        return sorted(found, key=lambda session: (session.started_at, session.id))

    @override
    async def handed_in(self, reader: AccountId) -> Sequence[HandedInReadingSession]:
        return [
            session
            for session in self.state.sessions.values()
            if session.reader == reader and isinstance(session, Completed | CompletedWithoutSummary)
        ]

    @override
    async def hold_of_book(self, book: BookId) -> Sequence[tuple[ReadingSessionId, AccountId]]:
        found = [
            (session.id, session.reader)
            for session in self.state.sessions.values()
            if session.book == book
        ]
        self.state.held.extend(each for each, _ in found if each not in self.state.held)
        return found

    @override
    async def discard(self, session_id: ReadingSessionId) -> None:
        self.state.discarded.add(session_id)
        _ = self.state.sessions.pop(session_id, None)
        _ = self.state.reading_times.pop(session_id, None)
        _ = self.state.pending.pop(session_id, None)
        assessment = self.state.assessments.pop(session_id, None)
        for question in () if assessment is None else assessment.questions:
            _ = self.state.answers.pop(question.id, None)
        for scan in [scan for scan in self.state.scans.values() if scan.session == session_id]:
            del self.state.scans[scan.id]
        _ = self.state.page_breaks.pop(session_id, None)
        for key in [k for k, each in self.state.raw_answers.items() if each.session == session_id]:
            del self.state.raw_answers[key]
        for scan_id in [
            k for k, each in self.state.kept_photos.items() if each.session == session_id
        ]:
            del self.state.kept_photos[scan_id]
        _ = self.state.pending_notes.pop(session_id, None)
        self.state.forget_notes(session_id)
        named = self.state.named.pop(session_id, None)
        for word in () if named is None else named.words:
            _ = self.state.explanations.pop(word.id, None)

    @override
    async def is_discarded(self, session_id: ReadingSessionId) -> bool:
        return session_id in self.state.discarded

    @override
    async def record_reading_time(self, stated: StatedReadingTime) -> None:
        self.state.reading_times[stated.session] = stated

    @override
    async def reading_times(
        self, sessions: Sequence[ReadingSessionId]
    ) -> Sequence[StatedReadingTime]:
        return [
            self.state.reading_times[each] for each in sessions if each in self.state.reading_times
        ]


@dataclass(frozen=True, slots=True)
class MemoryAssessments(Assessments):
    state: State

    @override
    async def enqueue(self, session: ReadingSessionId, due: datetime) -> None:
        self.state.pending[session] = Due(at=due, attempts=0)

    @override
    async def release(self, session: ReadingSessionId, language: Language, at: datetime) -> None:
        entry = self.state.pending.get(session)
        if entry is not None:
            due = at if entry.attempts == 0 else entry.at
            self.state.pending[session] = replace(entry, at=due, language=language)

    @override
    async def retry_now(self, pending: PendingAssessment, at: datetime) -> None:
        entry = self.state.pending.get(pending.session)
        if entry is not None:
            self.state.pending[pending.session] = replace(entry, at=at, attempts=pending.attempts)

    @override
    async def claim(self, at: datetime) -> PendingAssessment | None:
        due = [
            (entry.at, session) for session, entry in self.state.pending.items() if entry.at <= at
        ]
        if not due:
            return None
        _, session = min(due)
        entry = self.state.pending[session]
        return PendingAssessment(session=session, language=entry.language, attempts=entry.attempts)

    @override
    async def postpone(self, pending: PendingAssessment, until: datetime) -> None:
        entry = self.state.pending.get(pending.session)
        if entry is not None:
            attempts = pending.attempts + 1
            self.state.pending[pending.session] = replace(entry, at=until, attempts=attempts)

    @override
    async def record(self, assessment: Assessment) -> None:
        if assessment.session not in self.state.assessments:
            self.state.assessments[assessment.session] = replace(assessment, explanations=())
            self.state.explanations.update({each.word: each for each in assessment.explanations})
        _ = self.state.pending.pop(assessment.session, None)

    @override
    async def remove(self, session: ReadingSessionId) -> None:
        _ = self.state.pending.pop(session, None)

    @override
    async def pending_of(self, session: ReadingSessionId) -> PendingAssessment | None:
        entry = self.state.pending.get(session)
        if entry is None:
            return None
        return PendingAssessment(session=session, language=entry.language, attempts=entry.attempts)

    @override
    async def pending_of_sessions(
        self, sessions: Sequence[ReadingSessionId]
    ) -> Mapping[ReadingSessionId, PendingAssessment]:
        found = {session: await self.pending_of(session) for session in sessions}
        return {session: pending for session, pending in found.items() if pending is not None}

    @override
    async def of_session(self, session: ReadingSessionId) -> Assessment | None:
        return self.state.assessments.get(session)

    @override
    async def of_sessions(
        self, sessions: Sequence[ReadingSessionId]
    ) -> Mapping[ReadingSessionId, Assessment]:
        return {
            session: self.state.assessments[session]
            for session in sessions
            if session in self.state.assessments
        }

    @override
    async def add_answer(self, answer: Answer) -> None:
        _ = self.state.answers.setdefault(answer.question, answer)

    @override
    async def answers(self, session: ReadingSessionId) -> Sequence[Answer]:
        assessment = self.state.assessments.get(session)
        questions = () if assessment is None else assessment.questions
        return [
            self.state.answers[question.id]
            for question in questions
            if question.id in self.state.answers
        ]

    @override
    async def answers_of_sessions(
        self, sessions: Sequence[ReadingSessionId]
    ) -> Mapping[ReadingSessionId, Sequence[Answer]]:
        found = {session: await self.answers(session) for session in sessions}
        return {session: answers for session, answers in found.items() if answers}


@dataclass(frozen=True, slots=True)
class MemoryPages(Pages):
    state: State

    @override
    async def add(self, scan: Scan) -> bool:
        if scan.id in self.state.scans:
            return False
        self.state.scans[scan.id] = scan
        return True

    def placed(self, scan: Scan) -> Scan:
        """The scan with the last stop of its reading session, as it is now."""
        session = self.state.sessions.get(scan.session)
        stopped_at = None if session is None else last_stop_of(session)
        return scan if stopped_at is None else replace(scan, stopped_at=stopped_at)

    @override
    async def scan(self, scan_id: ScanId) -> Scan | None:
        found = self.state.scans.get(scan_id)
        return None if found is None else self.placed(found)

    @override
    async def hand_in(self, session_id: ReadingSessionId, at: datetime) -> None:
        for scan in list(self.state.scans.values()):
            if scan.session == session_id and scan.handed_in_at is None:
                self.state.scans[scan.id] = replace(scan, handed_in_at=at)

    @override
    async def count(self, session_id: ReadingSessionId) -> int:
        return sum(scan.session == session_id for scan in self.state.scans.values())

    def of(self, reader: AccountId, book: BookId) -> set[ReadingSessionId]:
        return {
            session.id
            for session in self.state.sessions.values()
            if (session.reader, session.book) == (reader, book)
        }

    @override
    async def clear(self, scan_id: ScanId) -> None:
        scan = self.state.scans.get(scan_id)
        if scan is not None:
            self.state.scans[scan_id] = replace(scan, pages=(), underlined=())

    @override
    async def history(self, reader: AccountId, book: BookId) -> Sequence[Scan]:
        sessions = self.of(reader, book)
        scans = (
            self.placed(scan) for scan in self.state.scans.values() if scan.session in sessions
        )
        return sorted(scans, key=lambda scan: (scan.taken_at, scan.id))

    @override
    async def finishes(self, reader: AccountId, book: BookId) -> Sequence[datetime]:
        return sorted(
            finished.finished_at
            for finished in self.state.finished
            if (finished.reader, finished.book) == (reader, book)
        )

    @override
    async def finish(self, finished: FinishedBook) -> None:
        self.state.finished.add(finished)

    @override
    async def remove_finishes(self, book: BookId, reader: AccountId | None) -> None:
        self.state.finished = {
            each
            for each in self.state.finished
            if each.book != book or (reader is not None and each.reader != reader)
        }

    @override
    async def all_finishes(self, reader: AccountId) -> Sequence[FinishedBook]:
        return [finished for finished in self.state.finished if finished.reader == reader]

    @override
    async def of_sessions(self, sessions: Sequence[ReadingSessionId]) -> Sequence[Scan]:
        scans = (
            self.placed(scan) for scan in self.state.scans.values() if scan.session in sessions
        )
        return sorted(scans, key=lambda scan: (scan.taken_at, scan.id))


@dataclass(frozen=True, slots=True)
class MemoryPageBreaks(PageBreaks):
    state: State

    @override
    async def add(self, session: ReadingSessionId, checked: PageBreak) -> bool:
        held = self.state.page_breaks.get(session, ())
        if any((each.first, each.second) == (checked.first, checked.second) for each in held):
            return False
        self.state.page_breaks[session] = (*held, checked)
        return True

    @override
    async def of_session(self, session: ReadingSessionId) -> Sequence[PageBreak]:
        held = self.state.page_breaks.get(session, ())
        return sorted(held, key=lambda each: (each.first, each.second))

    @override
    async def of_sessions(
        self, sessions: Sequence[ReadingSessionId]
    ) -> Mapping[ReadingSessionId, Sequence[PageBreak]]:
        return {
            session: await self.of_session(session)
            for session in sessions
            if session in self.state.page_breaks
        }


@dataclass(frozen=True, slots=True)
class MemoryStoryNotes(StoryNotes):
    state: State

    def holds(self, pending: PendingStoryNotes) -> bool:
        entry = self.state.pending_notes.get(pending.session)
        return entry is not None and entry.change == pending.change

    @override
    async def mark(self, session: ReadingSessionId, change: UUID, due: datetime) -> None:
        self.state.pending_notes[session] = DueNotes(at=due, attempts=0, change=change)

    @override
    async def claim(self, at: datetime) -> PendingStoryNotes | None:
        due = [
            (entry.at, session)
            for session, entry in self.state.pending_notes.items()
            if entry.at <= at
        ]
        if not due:
            return None
        _, session = min(due)
        entry = self.state.pending_notes[session]
        return PendingStoryNotes(session=session, change=entry.change, attempts=entry.attempts)

    @override
    async def postpone(self, pending: PendingStoryNotes, until: datetime) -> None:
        entry = self.state.pending_notes[pending.session]
        self.state.pending_notes[pending.session] = replace(
            entry, at=until, attempts=entry.attempts + 1
        )

    @override
    async def record(
        self, pending: PendingStoryNotes, notes: StoryNoteSet, *, is_done: bool
    ) -> bool:
        if not self.holds(pending):
            return False
        self.state.forget_notes(pending.session)
        self.state.story_notes[pending.session] = notes
        if is_done:
            del self.state.pending_notes[pending.session]
        return True

    @override
    async def remove(self, pending: PendingStoryNotes) -> bool:
        if not self.holds(pending):
            return False
        del self.state.pending_notes[pending.session]
        self.state.forget_notes(pending.session)
        return True

    @override
    async def of_book(self, reader: AccountId, book: BookId) -> Sequence[StoryNoteSet]:
        sessions = MemoryPages(self.state).of(reader, book)
        return [notes for session, notes in self.state.story_notes.items() if session in sessions]

    @override
    async def settled(self, session: ReadingSessionId) -> StoryNoteSet | Literal["pending"] | None:
        if session in self.state.pending_notes:
            return "pending"
        return self.state.story_notes.get(session)

    @override
    async def retellable(
        self, sessions: Sequence[ReadingSessionId]
    ) -> AbstractSet[ReadingSessionId]:
        told = {
            session
            for session, notes in self.state.story_notes.items()
            if any(
                note.quoted and isinstance(note.content, EventNote | CharacterNote)
                for note in notes.notes
            )
        }
        return set(sessions) & (told | self.state.pending_notes.keys())


@dataclass(frozen=True, slots=True)
class MemoryRetellings(Retellings):
    state: State

    @override
    async def add(self, session: ReadingSessionId, retelling: Retelling) -> None:
        if session not in self.state.story_notes:
            raise LookupError(f"reading session {session} has no story notes")
        _ = self.state.retellings.setdefault((session, retelling.language), retelling)

    @override
    async def of(self, session: ReadingSessionId, language: Language) -> Retelling | None:
        return self.state.retellings.get((session, language))


@dataclass(frozen=True, slots=True)
class MemoryUnknownWords(UnknownWords):
    state: State

    @override
    async def add(self, named: NamedWords) -> None:
        if named.session not in self.state.sessions:
            raise LookupError(f"reading session {named.session} is not stored")
        self.state.named[named.session] = named

    @override
    async def of_sessions(
        self, sessions: Sequence[ReadingSessionId]
    ) -> Mapping[ReadingSessionId, NamedWords]:
        return {each: self.state.named[each] for each in sessions if each in self.state.named}

    @override
    async def of_reader(self, reader: AccountId) -> Sequence[RecordedWord]:
        found: list[RecordedWord] = []
        for named in sorted(self.state.named.values(), key=lambda n: (n.named_at, n.session)):
            session = self.state.sessions[named.session]
            if session.reader != reader:
                continue
            language = self.state.books[session.book].language
            found.extend(
                RecordedWord(
                    id=word.id,
                    text=self._printed(word),
                    way=word.way,
                    session=session.id,
                    book=session.book,
                    language=language,
                    named_at=named.named_at,
                    started_at=session.started_at,
                    day=session.day,
                )
                for word in named.words
            )
        return found

    def _printed(self, word: UnknownWord) -> str:
        """The near match where one is stored, else the text of the hand-in."""
        explained = self.state.explanations.get(word.id)
        if explained is None or explained.near_match is None:
            return word.text
        return explained.near_match

    def word_questions(self, session: ReadingSessionId) -> Sequence[Question]:
        assessment = self.state.assessments.get(session)
        questions = () if assessment is None else assessment.questions
        return [question for question in questions if question.kind == "word"]

    @override
    async def askings(self, reader: AccountId) -> Sequence[Asking]:
        found: list[Asking] = []
        # A word of a deleted book is gone, and the question about it stays.
        stored = {word.id for named in self.state.named.values() for word in named.words}
        for session in self.state.sessions.values():
            if session.reader != reader:
                continue
            for question in self.word_questions(session.id):
                if question.word is None or question.word not in stored:
                    continue
                answer = self.state.answers.get(question.id)
                right = None if answer is None else answer.option == question.right
                found.append(
                    Asking(question.word, session.id, session.started_at, session.day, right)
                )
        for offer in self.state.offers.values():
            if offer.account != reader:
                continue
            for question in self.state.challenge_questions.get(offer.id, ()):
                answer = self.state.challenge_question_answers.get(question.id)
                if question.word is None or question.word not in stored or answer is None:
                    continue
                at = answer.answered_at
                right = answer.option == question.right
                found.append(Asking(question.word, offer.id, at, at.astimezone(UTC).date(), right))
        return found

    @override
    async def explanations(
        self, words: Sequence[UnknownWordId]
    ) -> Mapping[UnknownWordId, Explanation]:
        return {
            word: self.state.explanations[word] for word in words if word in self.state.explanations
        }

    @override
    async def questions_of(
        self, words: Sequence[UnknownWordId]
    ) -> Mapping[UnknownWordId, Question]:
        return {
            question.word: question
            for named in self.state.named.values()
            for question in self.word_questions(named.session)
            if question.word is not None
            and question.word in words
            and question.word in {word.id for word in named.words}
        }

    @override
    async def asked_in(self, session: ReadingSessionId) -> Mapping[UnknownWordId, AskedWord]:
        wanted = [question.word for question in self.word_questions(session)]
        return await self.named([word for word in wanted if word is not None])

    @override
    async def named(self, words: Sequence[UnknownWordId]) -> Mapping[UnknownWordId, AskedWord]:
        wanted = set(words)
        found: dict[UnknownWordId, AskedWord] = {}
        for named in self.state.named.values():
            for word in named.words:
                if word.id in wanted:
                    explained = self.state.explanations.get(word.id)
                    found[word.id] = AskedWord(
                        word=word.id,
                        text=self._printed(word),
                        session=named.session,
                        book=self.state.sessions[named.session].book,
                        explanation=None if explained is None else explained.text,
                    )
        return found


@dataclass(frozen=True, slots=True)
class MemoryChallenges(Challenges):
    state: State

    @override
    async def add(self, offer: ChallengeOffer, questions: Sequence[Question]) -> bool:
        if any(
            (each.account, each.offered_on) == (offer.account, offer.offered_on)
            for each in self.state.offers.values()
        ):
            return False
        self.state.offers[offer.id] = offer
        self.state.challenge_questions[offer.id] = tuple(questions)
        return True

    def stored(self, offer: ChallengeOffer) -> StoredChallenge:
        answers = self.state.challenge_answers.get(offer.id, ())
        return StoredChallenge(offer, tuple(sorted(answers, key=lambda each: each.answered_at)))

    @override
    async def newest(self, account: AccountId) -> StoredChallenge | None:
        found = await self.of_reader(account)
        return found[-1] if found else None

    @override
    async def of_reader(self, account: AccountId) -> Sequence[StoredChallenge]:
        own = [each for each in self.state.offers.values() if each.account == account]
        return [self.stored(each) for each in sorted(own, key=lambda o: (o.offered_at, o.id))]

    @override
    async def get(self, challenge: ChallengeId) -> StoredChallenge | None:
        """One unit of work runs at a time in a test, so there is nothing to hold."""
        offer = self.state.offers.get(challenge)
        return None if offer is None else self.stored(offer)

    @override
    async def questions_of(
        self, challenges: Sequence[ChallengeId]
    ) -> Mapping[ChallengeId, Sequence[ChallengeQuestion]]:
        return {
            challenge: [
                ChallengeQuestion(question, self.state.challenge_question_answers.get(question.id))
                for question in self.state.challenge_questions[challenge]
            ]
            for challenge in challenges
            if self.state.challenge_questions.get(challenge)
        }

    @override
    async def add_answer(self, challenge: ChallengeId, answer: ChallengeAnswer) -> None:
        if challenge not in self.state.offers:
            raise LookupError(f"challenge {challenge} is not stored")
        before = self.state.challenge_answers.get(challenge, ())
        self.state.challenge_answers[challenge] = (*before, answer)

    @override
    async def add_question_answer(self, answer: Answer) -> None:
        _ = self.state.challenge_question_answers.setdefault(answer.question, answer)


@dataclass(frozen=True, slots=True)
class MemoryPurchases(Purchases):
    state: State

    @override
    async def of_account(self, account: AccountId) -> Sequence[ThemePurchase]:
        own = [each for each in self.state.purchases.values() if each.account == account]
        return sorted(own, key=lambda each: (each.bought_at, each.theme))

    @override
    async def hold(self, account: AccountId) -> None:
        """One unit of work runs at a time in a test, so there is nothing to hold."""

    @override
    async def add(self, purchase: ThemePurchase) -> None:
        key = (purchase.account, purchase.theme)
        if key in self.state.purchases:
            raise ValueError(f"the account has bought {purchase.theme} already")
        self.state.purchases[key] = purchase


@dataclass(frozen=True, slots=True)
class MemoryKeptRecords(KeptRecords):
    state: State

    @override
    async def add_photo(self, photo: KeptPhoto) -> None:
        _ = self.state.kept_photos.setdefault(photo.scan, photo)

    @override
    async def add_answers(self, answers: Sequence[KeptAnswer]) -> None:
        for answer in answers:
            if answer.scan is not None:
                photo = self.state.kept_photos.get(answer.scan)
                if photo is None or photo.session != answer.session:
                    continue
            raw = replace(answer.raw, text=answer.raw.text.replace("\0", ""))
            self.state.raw_answers[answer.id] = replace(answer, raw=raw)

    def remove(self, photos: Sequence[ScanId], answers: Sequence[UUID]) -> Forgotten:
        for scan in photos:
            del self.state.kept_photos[scan]
        for answer in answers:
            del self.state.raw_answers[answer]
        return Forgotten(len(photos), len(answers))

    @override
    async def forget_photo(self, session: ReadingSessionId, scan: ScanId) -> None:
        photo = self.state.kept_photos.get(scan)
        photos = [scan] if photo is not None and photo.session == session else []
        answers = [
            each.id
            for each in self.state.raw_answers.values()
            if each.session == session and each.scan in (scan, None)
        ]
        _ = self.remove(photos, answers)

    @override
    async def forget_before(self, moment: datetime) -> Forgotten:
        photos = [each.scan for each in self.state.kept_photos.values() if each.kept_at <= moment]
        answers = [
            each.id
            for each in self.state.raw_answers.values()
            if (each.kept_at <= moment if each.scan is None else each.scan in photos)
        ]
        return self.remove(photos, answers)

    @override
    async def forget_all(self) -> Forgotten:
        return self.remove(list(self.state.kept_photos), list(self.state.raw_answers))

    @override
    async def sessions(self) -> Sequence[ReadingSessionId]:
        photos = {each.session for each in self.state.kept_photos.values()}
        return sorted(photos | {each.session for each in self.state.raw_answers.values()})

    @override
    async def of_session(self, session: ReadingSessionId) -> KeptOfSession:
        photos = sorted(
            (each for each in self.state.kept_photos.values() if each.session == session),
            key=lambda each: (each.kept_at, each.scan),
        )
        answers = sorted(
            (each for each in self.state.raw_answers.values() if each.session == session),
            key=lambda each: (each.kept_at, each.id),
        )
        listed = [ListedPhoto(each.scan, each.photo.media_type, each.kept_at) for each in photos]
        return KeptOfSession(listed, answers)

    @override
    async def photo(self, scan: ScanId) -> KeptPhoto | None:
        return self.state.kept_photos.get(scan)


@dataclass(frozen=True, slots=True)
class MemoryDictionaryEntries(DictionaryEntries):
    state: State

    @override
    async def of(
        self, dictionary: str, language: Language, words: Sequence[str], since: datetime
    ) -> Mapping[str, DictionaryEntry | None]:
        stored = self.state.dictionary_entries
        return {
            word: stored[dictionary, language, word][0]
            for word in words
            if (dictionary, language, word) in stored
            and stored[dictionary, language, word][1] > since
        }

    @override
    async def store(
        self,
        dictionary: str,
        language: Language,
        answers: Mapping[str, DictionaryEntry | None],
        at: datetime,
    ) -> None:
        for word, entry in answers.items():
            self.state.dictionary_entries[dictionary, language, word] = (entry, at)

    @override
    async def forget_before(self, moment: datetime) -> None:
        stored = self.state.dictionary_entries
        for key in [key for key, (_, at) in stored.items() if at <= moment]:
            del stored[key]

    @override
    async def forget_all(self) -> None:
        self.state.dictionary_entries.clear()


@dataclass(slots=True)
class ScriptedDictionary(Dictionary):
    """Holds the scripted entries, or gives the rejection, and records what it was asked."""

    entries: dict[str, DictionaryEntry] = field(default_factory=dict)
    rejected: Rejected[DictionaryRejection] | None = None
    version: str = "scripted-1"
    covered: frozenset[Language] = frozenset({Language("en"), Language("nl")})
    asked: list[tuple[Language, tuple[str, ...]]] = field(default_factory=list)
    # Called at each question, so that a test sees what holds during it.
    observe: Callable[[], Awaitable[None]] | None = None

    @property
    @override
    def name(self) -> str:
        return self.version

    @property
    @override
    def languages(self) -> frozenset[Language]:
        return self.covered

    @override
    async def look_up(
        self, language: Language, words: Sequence[str]
    ) -> Mapping[str, DictionaryEntry] | Rejected[DictionaryRejection]:
        self.asked.append((language, tuple(words)))
        if self.observe is not None:
            await self.observe()
        if self.rejected is not None:
            return self.rejected
        return {word: self.entries[word] for word in words if word in self.entries}


@dataclass(slots=True)
class ScriptedRawAnswerModels(RawAnswerModels):
    """Gives the scripted answers with their raw answers, and records what it was asked.

    Without a scripted answer it gives the answer that the other stand-ins give.
    """

    pages: ReadPages | Rejected[PageReaderRejection] = field(
        default_factory=lambda: Rejected("page_reading_unavailable")
    )
    page_answers: Sequence[RawAnswer] = ()
    underlines: Sequence[str] | Rejected[UnderlineRejection] = ()
    underline_answers: Sequence[RawAnswer] = ()
    assessment: Judgement | Rejected[AssessorRejection] | None = None
    assessment_answers: Sequence[RawAnswer] = ()
    read_in: list[Language] = field(default_factory=list)
    photos: list[Photo] = field(default_factory=list)
    assessed: list[AssessmentRequest] = field(default_factory=list)
    # Called at each question, so that a test sees and changes what holds during it.
    observe: Callable[[], Awaitable[None]] | None = None

    @override
    async def read_pages(
        self, photo: Photo, language: Language
    ) -> WithRawAnswers[ReadPages | Rejected[PageReaderRejection]]:
        self.read_in.append(language)
        if self.observe is not None:
            await self.observe()
        return WithRawAnswers(self.pages, self.page_answers)

    @override
    async def find_underlines(
        self, photo: Photo
    ) -> WithRawAnswers[Sequence[str] | Rejected[UnderlineRejection]]:
        self.photos.append(photo)
        if self.observe is not None:
            await self.observe()
        return WithRawAnswers(self.underlines, self.underline_answers)

    @override
    async def assess(
        self, request: AssessmentRequest
    ) -> WithRawAnswers[Judgement | Rejected[AssessorRejection]]:
        self.assessed.append(request)
        if self.observe is not None:
            await self.observe()
        answer = scripted_judgement(request) if self.assessment is None else self.assessment
        return WithRawAnswers(answer, self.assessment_answers)


@dataclass(frozen=True, slots=True)
class MemoryUnitOfWork(UnitOfWork):
    state: State

    @property
    @override
    def accounts(self) -> Accounts:
        return MemoryAccounts(self.state)

    @property
    @override
    def books(self) -> Books:
        return MemoryBooks(self.state)

    @property
    @override
    def reading_sessions(self) -> ReadingSessions:
        return MemoryReadingSessions(self.state)

    @property
    @override
    def assessments(self) -> Assessments:
        return MemoryAssessments(self.state)

    @property
    @override
    def pages(self) -> Pages:
        return MemoryPages(self.state)

    @property
    @override
    def page_breaks(self) -> PageBreaks:
        return MemoryPageBreaks(self.state)

    @property
    @override
    def story_notes(self) -> StoryNotes:
        return MemoryStoryNotes(self.state)

    @property
    @override
    def retellings(self) -> Retellings:
        return MemoryRetellings(self.state)

    @property
    @override
    def unknown_words(self) -> UnknownWords:
        return MemoryUnknownWords(self.state)

    @property
    @override
    def dictionary_entries(self) -> DictionaryEntries:
        return MemoryDictionaryEntries(self.state)

    @property
    @override
    def challenges(self) -> Challenges:
        return MemoryChallenges(self.state)

    @property
    @override
    def purchases(self) -> Purchases:
        return MemoryPurchases(self.state)

    @property
    @override
    def kept(self) -> KeptRecords:
        return MemoryKeptRecords(self.state)


@dataclass(slots=True)
class MemoryDatabase(Database):
    state: State = field(default_factory=State)
    # The units of work that are open now.
    open_units: int = 0

    @override
    @asynccontextmanager
    async def begin(self) -> AsyncGenerator[UnitOfWork]:
        working = self.state.copy()
        self.open_units += 1
        try:
            yield MemoryUnitOfWork(working)
        finally:
            self.open_units -= 1
        self.state = working

    @override
    async def reachable(self) -> bool:
        return True

    def pending_assessments(self) -> list[ReadingSessionId]:
        return list(self.state.pending)

    def link(self, book: BookId, account: AccountId) -> None:
        """Give a book to one more account, as the books from before they had owners are."""
        self.state.owners.add((book, account))

    def held_sessions(self) -> list[ReadingSessionId]:
        """Return the reading sessions that the last unit of work held."""
        return list(self.state.held)
