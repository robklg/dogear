"""The storage ports on PostgreSQL.

A unit of work is one transaction. A row read through ``ReadingSessions.get``
or ``Assessments.claim`` stays locked until the transaction ends, so
concurrent writes are resolved by PostgreSQL and never in memory.
"""

import asyncio
from collections import defaultdict
from collections.abc import AsyncGenerator, Mapping, Sequence
from collections.abc import Set as AbstractSet
from contextlib import asynccontextmanager
from dataclasses import asdict, dataclass, replace
from datetime import UTC, date, datetime, timedelta
from typing import Literal, assert_never, override
from uuid import UUID

from pydantic import TypeAdapter
from sqlalchemy import (
    Column,
    ColumnElement,
    NullPool,
    ScalarSelect,
    Text,
    and_,
    case,
    collate,
    delete,
    exists,
    func,
    or_,
    select,
    true,
    type_coerce,
    union,
    update,
)
from sqlalchemy.dialects.postgresql import ARRAY, aggregate_order_by, insert
from sqlalchemy.exc import InterfaceError, OperationalError
from sqlalchemy.exc import TimeoutError as PoolTimeoutError
from sqlalchemy.ext.asyncio import AsyncConnection, AsyncEngine, create_async_engine

from dogear_adapters.postgres.schema import (
    account_app_language,
    account_birth_date,
    account_book_languages,
    account_books,
    account_given_tier,
    account_goals,
    account_id,
    account_language,
    account_name,
    account_name_key,
    account_password_hash,
    account_role,
    account_theme,
    accounts,
    answer_answered_at,
    answer_kept_at,
    answer_kept_dictionary,
    answer_kept_id,
    answer_kept_instructions,
    answer_kept_kind,
    answer_kept_language,
    answer_kept_model,
    answer_kept_oldest,
    answer_kept_scan,
    answer_kept_session,
    answer_kept_stop_reason,
    answer_kept_text,
    answer_kept_youngest,
    answer_option,
    answer_question,
    answers,
    assessment_findings,
    assessment_summary,
    assessments,
    book_added_at,
    book_author,
    book_covers,
    book_language,
    book_language_account,
    book_language_position,
    book_page_count,
    book_title,
    books,
    break_answer,
    break_first,
    break_instructions,
    break_model,
    break_second,
    break_session,
    challenge_answers,
    challenge_book,
    challenge_id,
    challenge_kind,
    challenge_offered_at,
    challenge_offered_on,
    challenge_question_answers,
    challenge_questions,
    challenge_reader,
    challenge_target,
    challenge_usual,
    challenges,
    checked_at,
    checked_id,
    checked_model,
    checked_rubric,
    checked_session,
    choice_answered_at,
    choice_option,
    choice_question,
    cover_book,
    cover_image,
    dictionary_entries,
    discarded_reading_sessions,
    discarded_session,
    due_at,
    due_attempts,
    due_language,
    due_session,
    entry_dictionary,
    entry_language,
    entry_looked_up_at,
    entry_sources,
    entry_text,
    entry_word,
    explained_word,
    explanation_near_match,
    explanation_page,
    explanation_quote,
    explanation_text,
    finding_assessment,
    finding_kind,
    finding_page,
    finding_passage_quote,
    finding_position,
    finding_quoted,
    finding_summary_quote,
    finding_text,
    finished_at,
    finished_book,
    finished_books,
    finished_reader,
    kept_at,
    kept_content,
    kept_media_type,
    kept_photos,
    kept_scan,
    kept_session,
    named_at,
    named_session,
    named_words,
    note_kind,
    note_page,
    note_position,
    note_quote,
    note_quoted,
    note_session,
    note_set_instructions,
    note_set_model,
    note_set_session,
    note_what,
    note_who,
    note_why,
    notes_due_at,
    notes_due_attempts,
    notes_due_change,
    notes_due_session,
    owner_account,
    owner_book,
    page_breaks,
    page_digest,
    page_framing,
    page_legibility,
    page_number,
    page_orientation,
    page_position,
    page_scan,
    page_text,
    page_words,
    pages,
    pause_day,
    pause_place,
    pause_resumed_at,
    pause_session,
    pause_stopped_at,
    pending_assessments,
    pending_reading_session_assessments,
    pending_story_notes,
    pending_summary,
    purchase_account,
    purchase_bought_at,
    purchase_price,
    purchase_theme,
    question_assessment,
    question_first,
    question_kind,
    question_page,
    question_position,
    question_quote,
    question_right,
    question_second,
    question_text,
    question_third,
    question_word,
    questions,
    quizzed_challenge,
    quizzed_first,
    quizzed_id,
    quizzed_page,
    quizzed_position,
    quizzed_quote,
    quizzed_right,
    quizzed_second,
    quizzed_text,
    quizzed_third,
    quizzed_word,
    raw_answers,
    reading_pauses,
    reading_session_assessments,
    reading_sessions,
    reply_answered_at,
    reply_challenge,
    reply_choice,
    reply_day,
    retelling_instructions,
    retelling_language,
    retelling_model,
    retelling_session,
    retelling_text,
    retellings,
    scan_handed_in_at,
    scan_model,
    scan_retake_of,
    scan_session,
    scan_taken_at,
    scan_underlined,
    scans,
    session_book,
    session_completed_at,
    session_day,
    session_goals,
    session_reader,
    session_started_at,
    session_stopped_at,
    sign_in_account,
    sign_in_digest,
    sign_in_expires_at,
    sign_ins,
    stated_at,
    stated_minutes,
    stated_reading_times,
    stated_session,
    story_note_sets,
    story_notes,
    summaries,
    summary_id,
    summary_session,
    summary_text,
    summary_written_at,
    theme_purchases,
    unknown_words,
    word_explanations,
    word_id,
    word_position,
    word_session,
    word_text,
    word_way,
)
from dogear_adapters.postgres.schema import book_id as book_key
from dogear_adapters.postgres.schema import question_id as question_key
from dogear_adapters.postgres.schema import scan_id as scan_key
from dogear_adapters.postgres.schema import session_id as session_key
from dogear_application.ports import (
    Accounts,
    AskedWord,
    Assessments,
    Books,
    ChallengeQuestion,
    Challenges,
    Credential,
    Database,
    DictionaryEntries,
    DictionaryEntry,
    Forgotten,
    KeptAnswer,
    KeptOfSession,
    KeptPhoto,
    KeptRecords,
    ListedPhoto,
    LookedUp,
    PageBreaks,
    Pages,
    PasswordHash,
    PendingAssessment,
    PendingStoryNotes,
    Purchases,
    RawAnswer,
    RawAnswerKind,
    ReadingSessions,
    Retellings,
    StoredChallenge,
    StoryNotes,
    TokenDigest,
    ToldToModel,
    UnitOfWork,
    UnknownWords,
)
from dogear_domain.accounts import (
    Account,
    AccountName,
    BirthDate,
    Role,
    Theme,
    ThemePurchase,
    Tier,
    role_named,
    theme_named,
    tier_named,
)
from dogear_domain.assessment import (
    Answer,
    Assessment,
    Explanation,
    Finding,
    FindingKind,
    ModelId,
    Origin,
    Question,
    QuestionKind,
    RubricVersion,
)
from dogear_domain.books import Author, Book, BookTitle, Cover, PageCount
from dogear_domain.challenges import (
    ChallengeAnswer,
    ChallengeChoice,
    ChallengeKind,
    ChallengeOffer,
    choice_named,
    kind_named,
)
from dogear_domain.identifiers import (
    AccountId,
    AssessmentId,
    BookId,
    ChallengeId,
    QuestionId,
    ReadingSessionId,
    ScanId,
    SummaryId,
    UnknownWordId,
)
from dogear_domain.language import Language, parse_language
from dogear_domain.photo import Photo, PhotoMediaType
from dogear_domain.reading import (
    AwaitingSummary,
    BreakAnswer,
    CharacterNote,
    Completed,
    CompletedWithoutSummary,
    EventNote,
    FinishedBook,
    Framing,
    HandedInReadingSession,
    Legibility,
    NoteContent,
    OpenQuestionNote,
    Orientation,
    Page,
    PageBreak,
    PageDigest,
    PageText,
    Pause,
    Reading,
    ReadingSession,
    Retelling,
    Scan,
    StatedReadingTime,
    StoryNote,
    StoryNoteSet,
    Summary,
    SummaryText,
    UnfinishedReadingSession,
    break_answer_named,
    framing_named,
    legibility_named,
    orientation_named,
)
from dogear_domain.rejection import Rejected
from dogear_domain.skills import Skill, skill_named
from dogear_domain.words import (
    Asking,
    NamedWords,
    RecordedWord,
    UnknownWord,
    Way,
    way_named,
)
from dogear_logs.events import get_logger

logger = get_logger(__name__)

# The longest that the database may take to say that it is reachable.
REACHABLE_TIME_LIMIT = timedelta(seconds=2)


def create_engine(database_url: str, *, pooled: bool = True) -> AsyncEngine:
    """Every connection reports moments in UTC. A test asks for no pool.

    An error holds no parameter of its statement, so no stored text reaches a log.
    """
    return create_async_engine(
        database_url,
        connect_args={"options": "-c timezone=utc"},
        poolclass=None if pooled else NullPool,
        hide_parameters=True,
    )


def utc(moment: datetime) -> datetime:
    return moment.astimezone(UTC)


def role_of(stored: str) -> Role:
    role = role_named(stored)
    if role is None:
        raise ValueError(f"the database holds an unknown role: {stored}")
    return role


def framing_of(stored: str) -> Framing:
    framing = framing_named(stored)
    if framing is None:
        raise ValueError(f"the database holds an unknown framing: {stored}")
    return framing


def legibility_of(stored: str) -> Legibility:
    legibility = legibility_named(stored)
    if legibility is None:
        raise ValueError(f"the database holds an unknown legibility: {stored}")
    return legibility


def orientation_of(stored: str) -> Orientation:
    orientation = orientation_named(stored)
    if orientation is None:
        raise ValueError(f"the database holds an unknown orientation: {stored}")
    return orientation


def stored_language(stored: str) -> Language:
    language = parse_language(stored)
    if not isinstance(language, Rejected):
        return language
    raise ValueError(f"the database holds an unknown language: {stored}")


# The book languages of the account of the row, in order, in the same query.
# An account without any has none, which an aggregate reads as null.
account_languages = type_coerce(
    select(func.array_agg(aggregate_order_by(account_language, book_language_position)))
    .where(book_language_account == account_id)
    .scalar_subquery(),
    ARRAY[str](Text),
).label("book_languages")


def tier_stored(stored: str) -> Tier:
    tier = tier_named(stored)
    if tier is None:
        raise ValueError(f"the database holds an unknown tier: {stored}")
    return tier


def skill_stored(stored: str) -> Skill:
    skill = skill_named(stored)
    if skill is None:
        raise ValueError(f"the database holds an unknown skill: {stored}")
    return skill


def goals_stored(stored: Sequence[str]) -> tuple[Skill, ...]:
    return tuple(skill_stored(name) for name in stored)


def theme_stored(stored: str) -> Theme:
    theme = theme_named(stored)
    if theme is None:
        raise ValueError(f"the database holds an unknown theme: {stored}")
    return theme


# What each query that builds an account reads, in the order of `StoredAccount`.
account_columns = (
    account_id,
    account_name,
    account_role,
    account_languages,
    account_birth_date,
    account_given_tier,
    account_app_language,
    account_goals,
    account_theme,
)

type StoredAccount = tuple[
    UUID, str, str, Sequence[str] | None, date | None, str | None, str | None, list[str], str | None
]


def account_of(stored: StoredAccount) -> Account:
    identifier, name, role, languages, birth_date, given_tier, app_language, goals, theme = stored
    return Account(
        id=AccountId(identifier),
        name=AccountName(name),
        role=role_of(role),
        book_languages=tuple(stored_language(code) for code in languages or ()),
        birth_date=None if birth_date is None else BirthDate(birth_date),
        given_tier=None if given_tier is None else tier_stored(given_tier),
        app_language=None if app_language is None else stored_language(app_language),
        goals=goals_stored(goals),
        theme=None if theme is None else theme_stored(theme),
    )


@dataclass(frozen=True, slots=True)
class PostgresAccounts(Accounts):
    connection: AsyncConnection

    @override
    async def add(self, account: Account, password_hash: PasswordHash) -> bool:
        statement = (
            insert(accounts)
            .values(
                {
                    account_id: account.id,
                    account_name: account.name,
                    account_name_key: account.name.lower(),
                    account_role: account.role,
                    account_password_hash: password_hash,
                }
            )
            .on_conflict_do_nothing(index_elements=[account_name_key])
            .returning(account_id)
        )
        return (await self.connection.execute(statement)).one_or_none() is not None

    @override
    async def credential_by_name(self, name: AccountName) -> Credential | None:
        statement = select(*account_columns, account_password_hash).where(
            account_name_key == name.lower()
        )
        row = (await self.connection.execute(statement)).one_or_none()
        if row is None:
            return None
        # By position: a slice of a row would lose the type of each column.
        identifier, stored_name, role, languages, born, given, spoken, goals, theme, hashed = row
        account = account_of(
            (identifier, stored_name, role, languages, born, given, spoken, goals, theme)
        )
        return Credential(account=account, password_hash=PasswordHash(hashed))

    @override
    async def record_sign_in(
        self, digest: TokenDigest, account: AccountId, expires_at: datetime
    ) -> None:
        statement = insert(sign_ins).values(
            {sign_in_digest: digest, sign_in_account: account, sign_in_expires_at: expires_at}
        )
        _ = await self.connection.execute(statement)

    @override
    async def account_by_sign_in(self, digest: TokenDigest, at: datetime) -> Account | None:
        statement = (
            select(*account_columns)
            .join_from(sign_ins, accounts, sign_in_account == account_id)
            .where(sign_in_digest == digest, sign_in_expires_at > at)
        )
        row = (await self.connection.execute(statement)).one_or_none()
        return None if row is None else account_of((*row,))

    @override
    async def end_sign_in(self, digest: TokenDigest) -> None:
        _ = await self.connection.execute(delete(sign_ins).where(sign_in_digest == digest))

    @override
    async def set_book_languages(self, account: AccountId, languages: tuple[Language, ...]) -> None:
        _ = await self.connection.execute(
            select(account_id).where(account_id == account).with_for_update()
        )
        _ = await self.connection.execute(
            delete(account_book_languages).where(book_language_account == account)
        )
        if languages:
            _ = await self.connection.execute(
                insert(account_book_languages),
                [
                    {"account_id": account, "position": position, "language": language}
                    for position, language in enumerate(languages)
                ],
            )

    @override
    async def set_app_language(self, account: AccountId, language: Language | None) -> None:
        statement = (
            update(accounts).where(account_id == account).values({account_app_language: language})
        )
        _ = await self.connection.execute(statement)

    @override
    async def set_tier(
        self, account: AccountId, birth_date: BirthDate | None, given_tier: Tier | None
    ) -> None:
        statement = (
            update(accounts)
            .where(account_id == account)
            .values({account_birth_date: birth_date, account_given_tier: given_tier})
        )
        _ = await self.connection.execute(statement)

    @override
    async def set_goals(self, account: AccountId, goals: tuple[Skill, ...]) -> None:
        statement = (
            update(accounts).where(account_id == account).values({account_goals: list(goals)})
        )
        _ = await self.connection.execute(statement)

    @override
    async def set_theme(self, account: AccountId, theme: Theme | None) -> None:
        statement = update(accounts).where(account_id == account).values({account_theme: theme})
        _ = await self.connection.execute(statement)

    @override
    async def account(self, account: AccountId) -> Account | None:
        statement = select(*account_columns).where(account_id == account)
        row = (await self.connection.execute(statement)).one_or_none()
        return None if row is None else account_of((*row,))

    @override
    async def household(self) -> tuple[Account, ...]:
        statement = select(*account_columns).order_by(
            collate(func.lower(account_name), "C"), account_id
        )
        rows = (await self.connection.execute(statement)).all()
        return tuple(account_of((*row,)) for row in rows)


type Stored = tuple[str, str, int | None, str | None, bool]


def book_of(identifier: BookId, stored: Stored) -> Book:
    """The book of a row: title, language, page count, author, whether it has a cover."""
    title, language, page_count, author, has_cover = stored
    return Book(
        id=identifier,
        title=BookTitle(title),
        language=stored_language(language),
        page_count=None if page_count is None else PageCount(page_count),
        author=None if author is None else Author(author),
        has_cover=has_cover,
    )


# Whether a cover row exists. The picture itself is read by `cover` alone.
cover_exists = exists().where(cover_book == book_key)


@dataclass(frozen=True, slots=True)
class PostgresBooks(Books):
    connection: AsyncConnection

    @override
    async def add(
        self, book: Book, at: datetime, owner: AccountId, cover: Cover | None = None
    ) -> None:
        statement = insert(books).values(
            {
                book_key: book.id,
                book_title: book.title,
                book_language: book.language,
                book_author: book.author,
                book_page_count: book.page_count,
                book_added_at: at,
            }
        )
        _ = await self.connection.execute(statement)
        _ = await self.connection.execute(
            insert(account_books).values({owner_account: owner, owner_book: book.id})
        )
        if cover is not None:
            _ = await self.connection.execute(
                insert(book_covers).values({cover_book: book.id, cover_image: cover})
            )

    @override
    async def get(self, book_id: BookId) -> Book | None:
        statement = select(
            book_title, book_language, book_page_count, book_author, cover_exists
        ).where(book_key == book_id)
        row = (await self.connection.execute(statement)).one_or_none()
        if row is None:
            return None
        title, language, page_count, author, has_cover = row
        return book_of(book_id, (title, language, page_count, author, has_cover))

    @override
    async def list_all(self) -> Sequence[Book]:
        return await self._listed()

    @override
    async def list_of(self, account: AccountId) -> Sequence[Book]:
        return await self._listed(exists().where(owner_book == book_key, owner_account == account))

    @override
    async def is_seen(self, book_id: BookId, account: AccountId, *, every_book: bool) -> bool:
        statement = select(book_key).where(book_key == book_id)
        if not every_book:
            owned = exists().where(owner_book == book_key, owner_account == account)
            statement = statement.where(owned)
        return (await self.connection.execute(statement)).one_or_none() is not None

    @override
    async def owners(self) -> Mapping[BookId, AbstractSet[AccountId]]:
        found: defaultdict[BookId, set[AccountId]] = defaultdict(set)
        for book, account in await self.connection.execute(select(owner_book, owner_account)):
            found[BookId(book)].add(AccountId(account))
        return dict(found)

    async def _listed(self, *wanted: ColumnElement[bool]) -> Sequence[Book]:
        statement = (
            select(book_key, book_title, book_language, book_page_count, book_author, cover_exists)
            .where(*wanted)
            .order_by(book_added_at, book_key)
        )
        rows = (await self.connection.execute(statement)).all()
        return [
            book_of(BookId(identifier), (title, language, page_count, author, has_cover))
            for identifier, title, language, page_count, author, has_cover in rows
        ]

    @override
    async def cover(self, book_id: BookId) -> Cover | None:
        statement = select(cover_image).where(cover_book == book_id)
        stored = (await self.connection.execute(statement)).scalar_one_or_none()
        return None if stored is None else Cover(stored)

    @override
    async def hold(self, book_id: BookId) -> None:
        # A new row that names the book waits for this lock.
        statement = select(book_key).where(book_key == book_id).with_for_update()
        _ = await self.connection.execute(statement)

    @override
    async def unlink(self, book_id: BookId, account: AccountId) -> None:
        statement = delete(account_books).where(owner_book == book_id, owner_account == account)
        _ = await self.connection.execute(statement)

    @override
    async def has_owner(self, book_id: BookId) -> bool:
        statement = select(owner_book).where(owner_book == book_id).limit(1)
        return (await self.connection.execute(statement)).one_or_none() is not None

    @override
    async def remove(self, book_id: BookId) -> None:
        for gone in (
            delete(account_books).where(owner_book == book_id),
            delete(book_covers).where(cover_book == book_id),
            delete(books).where(book_key == book_id),
        ):
            _ = await self.connection.execute(gone)


def utc_if_any(moment: datetime | None) -> datetime | None:
    return None if moment is None else utc(moment)


def scan_id_if_any(identifier: UUID | None) -> ScanId | None:
    return None if identifier is None else ScanId(identifier)


type StoredSession = tuple[UUID, UUID, UUID, datetime, datetime | None, list[str], date | None]
# The stops, resumes and days of the pauses of a reading session, in order. None without a pause.
type StoredPauses = tuple[list[datetime] | None, list[datetime] | None, list[date | None] | None]


def of_pauses[Value](column: Column[Value]) -> ScalarSelect[list[Value] | None]:
    """A column of the pauses of the session of the query, read in the same statement as its row."""
    return (
        select(func.array_agg(aggregate_order_by(column, pause_place)))
        .where(pause_session == session_key)
        .scalar_subquery()
    )


def pauses_stored(stored: StoredPauses) -> tuple[Pause, ...]:
    stops, resumes, days = stored
    if stops is None or resumes is None or days is None:
        return ()
    return tuple(
        Pause(utc(stopped_at), utc(resumed_at), day)
        for stopped_at, resumed_at, day in zip(stops, resumes, days, strict=True)
    )


def without_summary(stored: StoredSession, pauses: StoredPauses) -> UnfinishedReadingSession:
    """The session of a row, as it is without a summary."""
    identifier, reader, book, started_at, stopped_at, goals, day = stored
    reading = Reading(
        id=ReadingSessionId(identifier),
        reader=AccountId(reader),
        book=BookId(book),
        started_at=utc(started_at),
        goals=goals_stored(goals),
        day=day,
        pauses=pauses_stored(pauses),
    )
    if stopped_at is None:
        return reading
    return AwaitingSummary(
        id=reading.id,
        reader=reading.reader,
        book=reading.book,
        started_at=reading.started_at,
        stopped_at=utc(stopped_at),
        goals=reading.goals,
        day=reading.day,
        pauses=reading.pauses,
    )


@dataclass(frozen=True, slots=True)
class PostgresReadingSessions(ReadingSessions):
    connection: AsyncConnection

    @override
    async def add(self, session: Reading) -> bool:
        statement = (
            insert(reading_sessions)
            .values(
                {
                    session_key: session.id,
                    session_reader: session.reader,
                    session_book: session.book,
                    session_started_at: session.started_at,
                    session_goals: list(session.goals),
                    session_day: session.day,
                }
            )
            .on_conflict_do_nothing(index_elements=[session_key])
            .returning(session_key)
        )
        return (await self.connection.execute(statement)).one_or_none() is not None

    @override
    async def get(self, session_id: ReadingSessionId) -> ReadingSession | None:
        return await self.stored(session_id, held=True)

    @override
    async def read(self, session_id: ReadingSessionId) -> ReadingSession | None:
        return await self.stored(session_id, held=False)

    async def stored(self, session_id: ReadingSessionId, *, held: bool) -> ReadingSession | None:
        """Return the session, with a lock on its row when it is held for a transition."""
        if held:
            # A statement of its own: the read below then sees what the holder before stored.
            lock = select(session_key).where(session_key == session_id).with_for_update()
            _ = await self.connection.execute(lock)
        started = select(
            session_reader,
            session_book,
            session_started_at,
            session_stopped_at,
            session_completed_at,
            session_goals,
            session_day,
            of_pauses(pause_stopped_at),
            of_pauses(pause_resumed_at),
            of_pauses(pause_day),
        ).where(session_key == session_id)
        row = (await self.connection.execute(started)).one_or_none()
        if row is None:
            return None
        reader, book, started_at, stopped_at, completed_at, goals, day, stops, resumes, days = row
        awaiting = without_summary(
            (session_id, reader, book, started_at, stopped_at, goals, day), (stops, resumes, days)
        )
        if isinstance(awaiting, Reading):
            return awaiting
        if completed_at is not None:
            return CompletedWithoutSummary(
                id=awaiting.id,
                reader=awaiting.reader,
                book=awaiting.book,
                started_at=awaiting.started_at,
                stopped_at=awaiting.stopped_at,
                completed_at=utc(completed_at),
                goals=awaiting.goals,
                day=awaiting.day,
                pauses=awaiting.pauses,
            )
        written = select(summary_id, summary_text, summary_written_at).where(
            summary_session == session_id
        )
        summary = (await self.connection.execute(written)).one_or_none()
        if summary is None:
            return awaiting
        identifier, text, written_at = summary
        return Completed(
            id=awaiting.id,
            reader=awaiting.reader,
            book=awaiting.book,
            started_at=awaiting.started_at,
            stopped_at=awaiting.stopped_at,
            summary=Summary(
                id=SummaryId(identifier), text=SummaryText(text), written_at=utc(written_at)
            ),
            goals=awaiting.goals,
            day=awaiting.day,
            pauses=awaiting.pauses,
        )

    @override
    async def record_timer(self, session: Reading | AwaitingSummary) -> None:
        stopped_at = None if isinstance(session, Reading) else session.stopped_at
        await self._record_intervals(session, stopped_at)

    async def _record_intervals(self, session: ReadingSession, stopped_at: datetime | None) -> None:
        statement = (
            update(reading_sessions)
            .where(session_key == session.id)
            .values({session_stopped_at: stopped_at})
        )
        _ = await self.connection.execute(statement)
        _ = await self.connection.execute(delete(reading_pauses).where(pause_session == session.id))
        rows = [
            {
                pause_session.name: session.id,
                pause_place.name: place,
                pause_stopped_at.name: pause.stopped_at,
                pause_resumed_at.name: pause.resumed_at,
                pause_day.name: pause.day,
            }
            for place, pause in enumerate(session.pauses)
        ]
        if rows:
            _ = await self.connection.execute(insert(reading_pauses), rows)

    @override
    async def record_stop(self, session: AwaitingSummary) -> None:
        statement = (
            update(reading_sessions)
            .where(session_key == session.id)
            .values({session_stopped_at: session.stopped_at})
        )
        _ = await self.connection.execute(statement)

    @override
    async def record_summary(self, session: Completed) -> None:
        await self._record_intervals(session, session.stopped_at)
        statement = insert(summaries).values(
            {
                summary_id: session.summary.id,
                summary_session: session.id,
                summary_text: session.summary.text,
                summary_written_at: session.summary.written_at,
            }
        )
        _ = await self.connection.execute(statement)

    @override
    async def record_completion(self, session: CompletedWithoutSummary) -> None:
        await self._record_intervals(session, session.stopped_at)
        statement = (
            update(reading_sessions)
            .where(session_key == session.id)
            .values({session_completed_at: session.completed_at})
        )
        _ = await self.connection.execute(statement)

    @override
    async def unfinished(self, reader: AccountId) -> Sequence[UnfinishedReadingSession]:
        statement = (
            select(
                session_key,
                session_reader,
                session_book,
                session_started_at,
                session_stopped_at,
                session_goals,
                session_day,
                of_pauses(pause_stopped_at),
                of_pauses(pause_resumed_at),
                of_pauses(pause_day),
            )
            .where(
                session_reader == reader,
                session_completed_at.is_(None),
                ~exists().where(summary_session == session_key),
            )
            .order_by(session_started_at, session_key)
        )
        rows = (await self.connection.execute(statement)).all()
        return [
            without_summary(
                (identifier, of_reader, book, started_at, stopped_at, goals, day),
                (stops, resumes, days),
            )
            for (
                identifier,
                of_reader,
                book,
                started_at,
                stopped_at,
                goals,
                day,
                stops,
                resumes,
                days,
            ) in rows
        ]

    @override
    async def handed_in(self, reader: AccountId) -> Sequence[HandedInReadingSession]:
        statement = (
            select(
                session_key,
                session_book,
                session_started_at,
                session_stopped_at,
                session_completed_at,
                summary_id,
                summary_text,
                summary_written_at,
                session_goals,
                session_day,
            )
            .join_from(reading_sessions, summaries, summary_session == session_key, isouter=True)
            .where(
                session_reader == reader,
                or_(session_completed_at.is_not(None), summary_id.is_not(None)),
            )
        )
        rows = (await self.connection.execute(statement)).all()
        paused = await self._pauses_of_reader(reader)
        found: list[HandedInReadingSession] = []
        for row in rows:
            session, book, started_at, stopped_at, completed_at, summary, text, written_at = row[:8]
            goals = goals_stored(row[8])
            day = row[9]
            pauses = tuple(paused.get(session, ()))
            if stopped_at is None:
                raise LookupError(f"reading session {session} is handed in and still runs")
            values = (
                ReadingSessionId(session),
                reader,
                BookId(book),
                utc(started_at),
                utc(stopped_at),
            )
            if completed_at is not None:
                found.append(
                    CompletedWithoutSummary(
                        *values,
                        completed_at=utc(completed_at),
                        goals=goals,
                        day=day,
                        pauses=pauses,
                    )
                )
            else:
                written = Summary(SummaryId(summary), SummaryText(text), utc(written_at))
                found.append(
                    Completed(*values, summary=written, goals=goals, day=day, pauses=pauses)
                )
        return found

    async def _pauses_of_reader(self, reader: AccountId) -> Mapping[UUID, Sequence[Pause]]:
        """The pauses of each reading session of the reader that has one, in one query."""
        statement = (
            select(pause_session, pause_stopped_at, pause_resumed_at, pause_day)
            .join_from(reading_pauses, reading_sessions, pause_session == session_key)
            .where(session_reader == reader)
            .order_by(pause_session, pause_place)
        )
        found: defaultdict[UUID, list[Pause]] = defaultdict(list)
        for session, stopped_at, resumed_at, day in await self.connection.execute(statement):
            found[session].append(Pause(utc(stopped_at), utc(resumed_at), day))
        return found

    @override
    async def hold_of_book(self, book: BookId) -> Sequence[tuple[ReadingSessionId, AccountId]]:
        statement = (
            select(session_key, session_reader)
            .where(session_book == book)
            .order_by(session_key)
            .with_for_update()
        )
        rows = await self.connection.execute(statement)
        return [(ReadingSessionId(session), AccountId(reader)) for session, reader in rows]

    async def _delete_hand_in(self, session_id: ReadingSessionId) -> None:
        """Delete what only a handed-in reading session has: its summary and what followed."""
        checked = select(checked_id).where(checked_session == session_id)
        asked = select(question_key).where(question_assessment.in_(checked))
        written = select(summary_id).where(summary_session == session_id)
        named = select(word_id).where(word_session == session_id)
        for gone in (
            delete(word_explanations).where(explained_word.in_(named)),
            delete(unknown_words).where(word_session == session_id),
            delete(named_words).where(named_session == session_id),
            delete(answers).where(answer_question.in_(asked)),
            delete(questions).where(question_assessment.in_(checked)),
            delete(assessment_findings).where(finding_assessment.in_(checked)),
            delete(reading_session_assessments).where(checked_session == session_id),
            delete(pending_reading_session_assessments).where(due_session == session_id),
            delete(pending_assessments).where(pending_summary.in_(written)),
            delete(assessments).where(assessment_summary.in_(written)),
            delete(summaries).where(summary_session == session_id),
            delete(stated_reading_times).where(stated_session == session_id),
        ):
            _ = await self.connection.execute(gone)

    @override
    async def discard(self, session_id: ReadingSessionId) -> None:
        await self._delete_hand_in(session_id)
        remembered = insert(discarded_reading_sessions).values({discarded_session: session_id})
        _ = await self.connection.execute(remembered.on_conflict_do_nothing())
        notes = PostgresStoryNotes(self.connection)
        await notes.end(session_id)
        await notes.delete_set(session_id)
        _ = await self.connection.execute(delete(page_breaks).where(break_session == session_id))
        _ = await PostgresKeptRecords(self.connection).delete_kept(
            kept_session == session_id, answer_kept_session == session_id
        )
        of_session = select(scan_key).where(scan_session == session_id)
        _ = await self.connection.execute(delete(pages).where(page_scan.in_(of_session)))
        _ = await self.connection.execute(delete(scans).where(scan_session == session_id))
        _ = await self.connection.execute(delete(reading_pauses).where(pause_session == session_id))
        _ = await self.connection.execute(delete(reading_sessions).where(session_key == session_id))

    @override
    async def is_discarded(self, session_id: ReadingSessionId) -> bool:
        statement = select(discarded_session).where(discarded_session == session_id)
        return (await self.connection.execute(statement)).one_or_none() is not None

    @override
    async def record_reading_time(self, stated: StatedReadingTime) -> None:
        values = {stated_minutes: stated.minutes, stated_at: stated.stated_at}
        statement = (
            insert(stated_reading_times)
            .values({stated_session: stated.session, **values})
            .on_conflict_do_update(index_elements=[stated_session], set_=values)
        )
        _ = await self.connection.execute(statement)

    @override
    async def reading_times(
        self, sessions: Sequence[ReadingSessionId]
    ) -> Sequence[StatedReadingTime]:
        statement = select(stated_session, stated_minutes, stated_at).where(
            stated_session.in_(sessions)
        )
        rows = await self.connection.execute(statement)
        return [
            StatedReadingTime(ReadingSessionId(session), minutes, utc(at))
            for session, minutes, at in rows
        ]


@dataclass(frozen=True, slots=True)
class PostgresAssessments(Assessments):
    connection: AsyncConnection

    @override
    async def enqueue(self, session: ReadingSessionId, due: datetime) -> None:
        statement = insert(pending_reading_session_assessments).values(
            {due_session: session, due_at: due, due_attempts: 0}
        )
        _ = await self.connection.execute(statement)

    @override
    async def release(self, session: ReadingSessionId, language: Language, at: datetime) -> None:
        statement = (
            update(pending_reading_session_assessments)
            .where(due_session == session)
            .values({due_language: language, due_at: case((due_attempts == 0, at), else_=due_at)})
        )
        _ = await self.connection.execute(statement)

    @override
    async def retry_now(self, pending: PendingAssessment, at: datetime) -> None:
        statement = (
            update(pending_reading_session_assessments)
            .where(due_session == pending.session)
            .values({due_at: at, due_attempts: pending.attempts})
        )
        _ = await self.connection.execute(statement)

    @override
    async def claim(self, at: datetime) -> PendingAssessment | None:
        statement = (
            select(due_session, due_language, due_attempts)
            .where(due_at <= at)
            .order_by(due_at, due_session)
            .limit(1)
            .with_for_update(skip_locked=True)
        )
        row = (await self.connection.execute(statement)).one_or_none()
        if row is None:
            return None
        session, language, attempts = row
        return PendingAssessment(
            session=ReadingSessionId(session),
            language=None if language is None else stored_language(language),
            attempts=attempts,
        )

    @override
    async def postpone(self, pending: PendingAssessment, until: datetime) -> None:
        statement = (
            update(pending_reading_session_assessments)
            .where(due_session == pending.session)
            .values({due_at: until, due_attempts: pending.attempts + 1})
        )
        _ = await self.connection.execute(statement)

    @override
    async def record(self, assessment: Assessment) -> None:
        stored = (
            insert(reading_session_assessments)
            .values(
                {
                    checked_id: assessment.id,
                    checked_session: assessment.session,
                    checked_model: assessment.origin.model,
                    checked_rubric: assessment.origin.rubric,
                    checked_at: assessment.assessed_at,
                }
            )
            .on_conflict_do_nothing(index_elements=[checked_session])
            .returning(checked_id)
        )
        if (await self.connection.execute(stored)).one_or_none() is not None:
            await self._add_contents(assessment)
        await self.remove(assessment.session)

    async def _add_contents(self, assessment: Assessment) -> None:
        for position, finding in enumerate(assessment.findings):
            added = insert(assessment_findings).values(
                {
                    finding_assessment: assessment.id,
                    finding_position: position,
                    finding_kind: finding.kind,
                    finding_text: finding.text,
                    finding_summary_quote: finding.summary_quote,
                    finding_passage_quote: finding.passage_quote,
                    finding_quoted: finding.quoted,
                    finding_page: finding.page,
                }
            )
            _ = await self.connection.execute(added)
        for position, question in enumerate(assessment.questions):
            first, second, third = question.options
            asked = insert(questions).values(
                {
                    question_key: question.id,
                    question_assessment: assessment.id,
                    question_position: position,
                    question_text: question.text,
                    question_first: first,
                    question_second: second,
                    question_third: third,
                    question_right: question.right,
                    question_quote: question.quote,
                    question_page: question.page,
                    question_kind: question.kind,
                    question_word: question.word,
                }
            )
            _ = await self.connection.execute(asked)
        for explanation in assessment.explanations:
            explained = insert(word_explanations).values(
                {
                    explained_word: explanation.word,
                    explanation_text: explanation.text,
                    explanation_quote: explanation.quote,
                    explanation_page: explanation.page,
                    explanation_near_match: explanation.near_match,
                }
            )
            _ = await self.connection.execute(explained)

    @override
    async def remove(self, session: ReadingSessionId) -> None:
        done = delete(pending_reading_session_assessments).where(due_session == session)
        _ = await self.connection.execute(done)

    @override
    async def pending_of(self, session: ReadingSessionId) -> PendingAssessment | None:
        return (await self.pending_of_sessions([session])).get(session)

    @override
    async def pending_of_sessions(
        self, sessions: Sequence[ReadingSessionId]
    ) -> Mapping[ReadingSessionId, PendingAssessment]:
        statement = select(due_session, due_language, due_attempts).where(due_session.in_(sessions))
        rows = await self.connection.execute(statement)
        return {
            ReadingSessionId(session): PendingAssessment(
                session=ReadingSessionId(session),
                language=None if language is None else stored_language(language),
                attempts=attempts,
            )
            for session, language, attempts in rows
        }

    @override
    async def of_session(self, session: ReadingSessionId) -> Assessment | None:
        return (await self.of_sessions([session])).get(session)

    @override
    async def of_sessions(
        self, sessions: Sequence[ReadingSessionId]
    ) -> Mapping[ReadingSessionId, Assessment]:
        statement = select(
            checked_id, checked_session, checked_model, checked_rubric, checked_at
        ).where(checked_session.in_(sessions))
        rows = (await self.connection.execute(statement)).all()
        identifiers = [identifier for identifier, *_ in rows]
        findings = await self._findings(identifiers)
        questions_of = await self._questions(identifiers)
        return {
            ReadingSessionId(session): Assessment(
                id=AssessmentId(identifier),
                session=ReadingSessionId(session),
                findings=tuple(findings[identifier]),
                questions=tuple(questions_of[identifier]),
                origin=Origin(model=ModelId(model), rubric=RubricVersion(rubric)),
                assessed_at=utc(assessed_at),
            )
            for identifier, session, model, rubric, assessed_at in rows
        }

    async def _findings(self, assessments_of: Sequence[UUID]) -> Mapping[UUID, list[Finding]]:
        statement = (
            select(
                finding_assessment,
                finding_kind,
                finding_text,
                finding_summary_quote,
                finding_passage_quote,
                finding_quoted,
                finding_page,
            )
            .where(finding_assessment.in_(assessments_of))
            .order_by(finding_assessment, finding_position)
        )
        rows = await self.connection.execute(statement)
        found: defaultdict[UUID, list[Finding]] = defaultdict(list)
        for assessment, kind, text, summary_quote, passage_quote, quoted, page in rows:
            found[assessment].append(
                Finding(finding_kind_of(kind), text, summary_quote, passage_quote, quoted, page)
            )
        return found

    async def _questions(self, assessments_of: Sequence[UUID]) -> Mapping[UUID, list[Question]]:
        statement = (
            select(question_assessment, *question_columns)
            .where(question_assessment.in_(assessments_of))
            .order_by(question_assessment, question_position)
        )
        rows = await self.connection.execute(statement)
        found: defaultdict[UUID, list[Question]] = defaultdict(list)
        for row in rows:
            assessment: UUID = row[0]
            stored: StoredQuestion = row[1:]
            found[assessment].append(question_of(stored))
        return found

    @override
    async def add_answer(self, answer: Answer) -> None:
        statement = (
            insert(answers)
            .values(
                {
                    answer_question: answer.question,
                    answer_option: answer.option,
                    answer_answered_at: answer.answered_at,
                }
            )
            .on_conflict_do_nothing(index_elements=[answer_question])
        )
        _ = await self.connection.execute(statement)

    @override
    async def answers(self, session: ReadingSessionId) -> Sequence[Answer]:
        return (await self.answers_of_sessions([session])).get(session, ())

    @override
    async def answers_of_sessions(
        self, sessions: Sequence[ReadingSessionId]
    ) -> Mapping[ReadingSessionId, Sequence[Answer]]:
        statement = (
            select(checked_session, answer_question, answer_option, answer_answered_at)
            .join_from(answers, questions, answer_question == question_key)
            .join(reading_session_assessments, question_assessment == checked_id)
            .where(checked_session.in_(sessions))
            .order_by(checked_session, question_position)
        )
        rows = await self.connection.execute(statement)
        found: defaultdict[ReadingSessionId, list[Answer]] = defaultdict(list)
        for session, question, option, answered_at in rows:
            found[ReadingSessionId(session)].append(
                Answer(QuestionId(question), option, utc(answered_at))
            )
        return dict(found)


type StoredPage = tuple[
    int | None, int | None, str | None, str | None, str | None, str | None, str | None
]


@dataclass(frozen=True, slots=True)
class PostgresPages(Pages):
    connection: AsyncConnection

    @override
    async def add(self, scan: Scan) -> bool:
        statement = (
            insert(scans)
            .values(
                {
                    scan_key: scan.id,
                    scan_session: scan.session,
                    scan_taken_at: scan.taken_at,
                    scan_model: scan.model,
                    scan_handed_in_at: scan.handed_in_at,
                    scan_retake_of: scan.retake_of,
                    scan_underlined: list(scan.underlined),
                }
            )
            .on_conflict_do_nothing(index_elements=[scan_key])
            .returning(scan_key)
        )
        if (await self.connection.execute(statement)).one_or_none() is None:
            return False
        if scan.pages:
            rows = [
                {
                    page_scan.name: scan.id,
                    page_position.name: position,
                    page_number.name: page.number,
                    page_words.name: page.words,
                    page_digest.name: page.digest,
                    page_text.name: page.text,
                    page_framing.name: page.framing,
                    page_legibility.name: page.legibility,
                    page_orientation.name: page.orientation,
                }
                for position, page in enumerate(scan.pages)
            ]
            _ = await self.connection.execute(insert(pages), rows)
        return True

    async def stored(self, *conditions: ColumnElement[bool]) -> Sequence[Scan]:
        """The scans that meet the conditions, with their pages, in one query."""
        # An earlier version recorded no moment, and counted pages in the order of the stops.
        with_summary = case((summary_session.is_not(None), session_stopped_at))
        # A reading session that runs again has its last stop in its last pause.
        last_pause = (
            select(func.max(pause_stopped_at)).where(pause_session == session_key).scalar_subquery()
        )
        statement = (
            select(
                scan_key,
                scan_session,
                func.coalesce(session_stopped_at, last_pause),
                func.coalesce(scan_handed_in_at, with_summary),
                scan_taken_at,
                scan_model,
                scan_retake_of,
                scan_underlined,
                page_number,
                page_words,
                page_digest,
                page_text,
                page_framing,
                page_legibility,
                page_orientation,
            )
            .join_from(scans, reading_sessions, scan_session == session_key)
            .join(summaries, summary_session == session_key, isouter=True)
            .join(pages, page_scan == scan_key, isouter=True)
            .where(*conditions)
            .order_by(scan_taken_at, scan_key, page_position)
        )
        found: dict[ScanId, Scan] = {}
        for row in (await self.connection.execute(statement)).all():
            identifier, session, stopped_at, handed_in_at, taken_at, model, retake_of = row[:7]
            underlined: Sequence[str] = row[7]
            stored: StoredPage = row[8:]
            # A session that has no stop gives none, whatever the type of the column says.
            stop = utc_if_any(stopped_at)
            if stop is None:
                raise LookupError(f"scan {identifier} belongs to a reading session without a stop")
            scan = found.get(ScanId(identifier)) or Scan(
                id=ScanId(identifier),
                session=ReadingSessionId(session),
                stopped_at=stop,
                handed_in_at=utc_if_any(handed_in_at),
                taken_at=utc(taken_at),
                model=model,
                pages=(),
                retake_of=scan_id_if_any(retake_of),
                underlined=tuple(underlined),
            )
            found[scan.id] = with_page(scan, stored)
        return list(found.values())

    @override
    async def scan(self, scan_id: ScanId) -> Scan | None:
        found = await self.stored(scan_key == scan_id)
        return found[0] if found else None

    @override
    async def clear(self, scan_id: ScanId) -> None:
        _ = await self.connection.execute(delete(pages).where(page_scan == scan_id))
        emptied = update(scans).where(scan_key == scan_id).values({scan_underlined: []})
        _ = await self.connection.execute(emptied)

    @override
    async def hand_in(self, session_id: ReadingSessionId, at: datetime) -> None:
        statement = (
            update(scans)
            .where(scan_session == session_id, scan_handed_in_at.is_(None))
            .values({scan_handed_in_at: at})
        )
        _ = await self.connection.execute(statement)

    @override
    async def count(self, session_id: ReadingSessionId) -> int:
        statement = select(func.count()).select_from(scans).where(scan_session == session_id)
        return (await self.connection.execute(statement)).scalar_one()

    @override
    async def history(self, reader: AccountId, book: BookId) -> Sequence[Scan]:
        return await self.stored(session_reader == reader, session_book == book)

    @override
    async def finishes(self, reader: AccountId, book: BookId) -> Sequence[datetime]:
        statement = (
            select(finished_at)
            .where(finished_reader == reader, finished_book == book)
            .order_by(finished_at)
        )
        return [utc(moment) for moment in (await self.connection.execute(statement)).scalars()]

    @override
    async def remove_finishes(self, book: BookId, reader: AccountId | None) -> None:
        statement = delete(finished_books).where(finished_book == book)
        if reader is not None:
            statement = statement.where(finished_reader == reader)
        _ = await self.connection.execute(statement)

    @override
    async def all_finishes(self, reader: AccountId) -> Sequence[FinishedBook]:
        statement = select(finished_book, finished_at).where(finished_reader == reader)
        return [
            FinishedBook(reader, BookId(book), utc(moment))
            for book, moment in (await self.connection.execute(statement)).all()
        ]

    @override
    async def of_sessions(self, sessions: Sequence[ReadingSessionId]) -> Sequence[Scan]:
        return await self.stored(scan_session.in_(sessions))

    @override
    async def finish(self, finished: FinishedBook) -> None:
        record = insert(finished_books).values(
            {
                finished_reader: finished.reader,
                finished_book: finished.book,
                finished_at: finished.finished_at,
            }
        )
        _ = await self.connection.execute(record.on_conflict_do_nothing())


def with_page(scan: Scan, stored: StoredPage) -> Scan:
    """The scan with the page of a row added, when the row holds one."""
    number, words, digest, text, framing, legibility, orientation = stored
    if words is None or digest is None:
        return scan
    page = Page(
        number=number,
        words=words,
        digest=PageDigest(digest),
        text=None if text is None else PageText(text),
        framing=None if framing is None else framing_of(framing),
        legibility=None if legibility is None else legibility_of(legibility),
        orientation=None if orientation is None else orientation_of(orientation),
    )
    return replace(scan, pages=(*scan.pages, page))


def note_row(session: ReadingSessionId, position: int, note: StoryNote) -> dict[str, object]:
    who: str | None = None
    why: str | None = None
    match note.content:
        case EventNote():
            kind, what, why = "event", note.content.what, note.content.why
        case CharacterNote():
            kind, who, what = "character", note.content.who, note.content.what
        case OpenQuestionNote():
            kind, what = "open_question", note.content.question
        case _:
            assert_never(note.content)
    return {
        note_session.name: session,
        note_position.name: position,
        note_kind.name: kind,
        note_who.name: who,
        note_what.name: what,
        note_why.name: why,
        note_quote.name: note.content.quote,
        note_quoted.name: note.quoted,
        note_page.name: note.page,
    }


def content_of(kind: str, who: str | None, what: str, why: str | None, quote: str) -> NoteContent:
    match kind:
        case "event" if why is not None:
            return EventNote(what=what, why=why, quote=quote)
        case "character" if who is not None:
            return CharacterNote(who=who, what=what, quote=quote)
        case "open_question":
            return OpenQuestionNote(question=what, quote=quote)
        case _:
            raise ValueError(f"the database holds a story note of an unknown kind: {kind}")


type StoredNote = tuple[
    str | None, str | None, str | None, str | None, str | None, bool | None, int | None
]


def with_note(notes: StoryNoteSet, stored: StoredNote) -> StoryNoteSet:
    """The set with the note of a row added, when the row holds one."""
    kind, who, what, why, quote, quoted, page = stored
    if kind is None or what is None or quote is None or quoted is None:
        return notes
    note = StoryNote(content_of(kind, who, what, why, quote), quoted, page)
    return replace(notes, notes=(*notes.notes, note))


@dataclass(frozen=True, slots=True)
class PostgresStoryNotes(StoryNotes):
    connection: AsyncConnection

    @override
    async def mark(self, session: ReadingSessionId, change: UUID, due: datetime) -> None:
        values = {notes_due_change: change, notes_due_at: due, notes_due_attempts: 0}
        statement = insert(pending_story_notes).values({notes_due_session: session, **values})
        _ = await self.connection.execute(
            statement.on_conflict_do_update(
                index_elements=[notes_due_session],
                set_={column.name: value for column, value in values.items()},
            )
        )

    @override
    async def claim(self, at: datetime) -> PendingStoryNotes | None:
        statement = (
            select(notes_due_session, notes_due_change, notes_due_attempts)
            .where(notes_due_at <= at)
            .order_by(notes_due_at)
            .limit(1)
            .with_for_update(skip_locked=True)
        )
        row = (await self.connection.execute(statement)).one_or_none()
        if row is None:
            return None
        session, change, attempts = row
        return PendingStoryNotes(ReadingSessionId(session), change, attempts)

    @override
    async def postpone(self, pending: PendingStoryNotes, until: datetime) -> None:
        statement = (
            update(pending_story_notes)
            .where(notes_due_session == pending.session)
            .values({notes_due_at: until, notes_due_attempts: pending.attempts + 1})
        )
        _ = await self.connection.execute(statement)

    async def holds(self, pending: PendingStoryNotes) -> bool:
        """Whether the photos are those of the claim, with a lock that keeps them so."""
        statement = (
            select(notes_due_change).where(notes_due_session == pending.session).with_for_update()
        )
        return (await self.connection.execute(statement)).scalar_one_or_none() == pending.change

    async def delete_set(self, session: ReadingSessionId) -> None:
        """Remove the notes of a reading session, with what was written from them."""
        _ = await self.connection.execute(delete(retellings).where(retelling_session == session))
        _ = await self.connection.execute(delete(story_notes).where(note_session == session))
        _ = await self.connection.execute(
            delete(story_note_sets).where(note_set_session == session)
        )

    async def end(self, session: ReadingSessionId) -> None:
        _ = await self.connection.execute(
            delete(pending_story_notes).where(notes_due_session == session)
        )

    @override
    async def record(
        self, pending: PendingStoryNotes, notes: StoryNoteSet, *, is_done: bool
    ) -> bool:
        if not await self.holds(pending):
            return False
        await self.delete_set(pending.session)
        stored = insert(story_note_sets).values(
            {
                note_set_session: pending.session,
                note_set_model: notes.model,
                note_set_instructions: notes.instructions,
            }
        )
        _ = await self.connection.execute(stored)
        if notes.notes:
            rows = [
                note_row(pending.session, position, note)
                for position, note in enumerate(notes.notes)
            ]
            _ = await self.connection.execute(insert(story_notes), rows)
        if is_done:
            await self.end(pending.session)
        return True

    @override
    async def remove(self, pending: PendingStoryNotes) -> bool:
        if not await self.holds(pending):
            return False
        await self.delete_set(pending.session)
        await self.end(pending.session)
        return True

    @override
    async def of_book(self, reader: AccountId, book: BookId) -> Sequence[StoryNoteSet]:
        return await self.sets(session_reader == reader, session_book == book)

    @override
    async def settled(self, session: ReadingSessionId) -> StoryNoteSet | Literal["pending"] | None:
        due = select(notes_due_session).where(notes_due_session == session)
        if (await self.connection.execute(due)).one_or_none() is not None:
            return "pending"
        found = await self.sets(note_set_session == session)
        return found[0] if found else None

    @override
    async def retellable(
        self, sessions: Sequence[ReadingSessionId]
    ) -> AbstractSet[ReadingSessionId]:
        statement = union(
            select(note_session).where(
                note_session.in_(sessions), note_quoted, note_kind.in_(["event", "character"])
            ),
            select(notes_due_session).where(notes_due_session.in_(sessions)),
        )
        found = (await self.connection.execute(statement)).scalars()
        return {ReadingSessionId(session) for session in found}

    async def sets(self, *conditions: ColumnElement[bool]) -> Sequence[StoryNoteSet]:
        """The notes of the reading sessions that meet the conditions, in one query."""
        statement = (
            select(
                note_set_session,
                note_set_model,
                note_set_instructions,
                note_kind,
                note_who,
                note_what,
                note_why,
                note_quote,
                note_quoted,
                note_page,
            )
            .join_from(story_note_sets, reading_sessions, note_set_session == session_key)
            .join(story_notes, note_session == note_set_session, isouter=True)
            .where(*conditions)
            .order_by(note_set_session, note_position)
        )
        found: dict[ReadingSessionId, StoryNoteSet] = {}
        for row in (await self.connection.execute(statement)).all():
            session, model, instructions = row[:3]
            note: StoredNote = row[3:]
            held = found.get(ReadingSessionId(session)) or StoryNoteSet(
                ReadingSessionId(session), model, instructions, ()
            )
            found[held.session] = with_note(held, note)
        return list(found.values())


@dataclass(frozen=True, slots=True)
class PostgresRetellings(Retellings):
    connection: AsyncConnection

    @override
    async def add(self, session: ReadingSessionId, retelling: Retelling) -> None:
        statement = insert(retellings).values(
            {
                retelling_session: session,
                retelling_language: retelling.language,
                retelling_text: retelling.text,
                retelling_model: retelling.model,
                retelling_instructions: retelling.instructions,
            }
        )
        _ = await self.connection.execute(statement.on_conflict_do_nothing())

    @override
    async def of(self, session: ReadingSessionId, language: Language) -> Retelling | None:
        statement = select(retelling_text, retelling_model, retelling_instructions).where(
            retelling_session == session, retelling_language == language
        )
        row = (await self.connection.execute(statement)).one_or_none()
        if row is None:
            return None
        text, model, instructions = row
        return Retelling(language, text, model, instructions)


def finding_kind_of(name: str) -> FindingKind:
    match name:
        case "misunderstanding" | "missing":
            return name
        case _:
            raise ValueError(f"the database holds a finding of an unknown kind: {name}")


def question_kind_of(name: str) -> QuestionKind:
    match name:
        case "basic" | "inferential" | "word":
            return name
        case _:
            raise ValueError(f"the database holds a question of an unknown kind: {name}")


# What each query that builds a question reads, in the order of `StoredQuestion`.
# The word of an unknown word: the near match where one is stored, else that of the hand-in.
printed_word = func.coalesce(explanation_near_match, word_text)
question_columns = (
    question_key,
    question_text,
    question_first,
    question_second,
    question_third,
    question_right,
    question_quote,
    question_page,
    question_kind,
    question_word,
)

type StoredQuestion = tuple[UUID, str, str, str, str, int, str, int | None, str, UUID | None]


def question_of(stored: StoredQuestion) -> Question:
    identifier, text, first, second, third, right, quote, page, kind, word = stored
    return Question(
        QuestionId(identifier),
        text,
        (first, second, third),
        right,
        quote,
        page,
        question_kind_of(kind),
        None if word is None else UnknownWordId(word),
    )


def answer_of(name: str) -> BreakAnswer:
    answer = break_answer_named(name)
    if answer is None:
        raise ValueError(f"the database holds a page break of an unknown answer: {name}")
    return answer


@dataclass(frozen=True, slots=True)
class PostgresPageBreaks(PageBreaks):
    connection: AsyncConnection

    @override
    async def add(self, session: ReadingSessionId, checked: PageBreak) -> bool:
        statement = (
            insert(page_breaks)
            .values(
                {
                    break_session: session,
                    break_first: checked.first,
                    break_second: checked.second,
                    break_answer: checked.answer,
                    break_model: checked.model,
                    break_instructions: checked.instructions,
                }
            )
            .on_conflict_do_nothing()
            .returning(break_session)
        )
        return (await self.connection.execute(statement)).one_or_none() is not None

    @override
    async def of_session(self, session: ReadingSessionId) -> Sequence[PageBreak]:
        statement = (
            select(break_first, break_second, break_answer, break_model, break_instructions)
            .where(break_session == session)
            .order_by(break_first, break_second)
        )
        return [
            PageBreak(PageDigest(first), PageDigest(second), answer_of(answer), model, instructions)
            for first, second, answer, model, instructions in (
                await self.connection.execute(statement)
            ).all()
        ]

    @override
    async def of_sessions(
        self, sessions: Sequence[ReadingSessionId]
    ) -> Mapping[ReadingSessionId, Sequence[PageBreak]]:
        statement = (
            select(
                break_session,
                break_first,
                break_second,
                break_answer,
                break_model,
                break_instructions,
            )
            .where(break_session.in_(sessions))
            .order_by(break_session, break_first, break_second)
        )
        found: defaultdict[ReadingSessionId, list[PageBreak]] = defaultdict(list)
        for session, first, second, answer, model, instructions in (
            await self.connection.execute(statement)
        ).all():
            found[ReadingSessionId(session)].append(
                PageBreak(
                    PageDigest(first), PageDigest(second), answer_of(answer), model, instructions
                )
            )
        return dict(found)


def way_of(name: str) -> Way:
    way = way_named(name)
    if way is None:
        raise ValueError(f"the database holds a word named in an unknown way: {name}")
    return way


def stored_word(word: UUID | None, text: str | None, way: str | None) -> UnknownWord | None:
    """The word of a row of an outer join. A reader who knew every word has a row without one."""
    if word is None or text is None or way is None:
        return None
    return UnknownWord(UnknownWordId(word), text, way_of(way))


def chosen_right(option: int | None, right: int) -> bool | None:
    """Whether the chosen option of an outer join is the right one, or None without an answer."""
    return None if option is None else option == right


@dataclass(frozen=True, slots=True)
class PostgresUnknownWords(UnknownWords):
    connection: AsyncConnection

    @override
    async def add(self, named: NamedWords) -> None:
        statement = insert(named_words).values(
            {named_session: named.session, named_at: named.named_at}
        )
        _ = await self.connection.execute(statement)
        if not named.words:
            return
        rows = [
            {
                word_id.name: word.id,
                word_session.name: named.session,
                word_position.name: position,
                word_text.name: word.text,
                word_way.name: word.way,
            }
            for position, word in enumerate(named.words)
        ]
        _ = await self.connection.execute(insert(unknown_words), rows)

    @override
    async def of_sessions(
        self, sessions: Sequence[ReadingSessionId]
    ) -> Mapping[ReadingSessionId, NamedWords]:
        statement = (
            select(named_session, named_at, word_id, word_text, word_way)
            .join_from(named_words, unknown_words, word_session == named_session, isouter=True)
            .where(named_session.in_(sessions))
            .order_by(named_session, word_position)
        )
        found: dict[ReadingSessionId, NamedWords] = {}
        for session, at, word, text, way in (await self.connection.execute(statement)).all():
            session_id = ReadingSessionId(session)
            named = found.get(session_id) or NamedWords(session_id, (), utc(at))
            stored = stored_word(word, text, way)
            if stored is not None:
                named = replace(named, words=(*named.words, stored))
            found[session_id] = named
        return found

    @override
    async def of_reader(self, reader: AccountId) -> Sequence[RecordedWord]:
        statement = (
            select(
                word_id,
                printed_word,
                word_way,
                session_key,
                session_book,
                book_language,
                named_at,
                session_started_at,
                session_day,
            )
            .join_from(unknown_words, named_words, word_session == named_session)
            .join(reading_sessions, named_session == session_key)
            .join(books, session_book == book_key)
            .join(word_explanations, explained_word == word_id, isouter=True)
            .where(session_reader == reader)
            .order_by(named_at, session_key, word_position)
        )
        rows = await self.connection.execute(statement)
        return [
            RecordedWord(
                id=UnknownWordId(word),
                text=text,
                way=way_of(way),
                session=ReadingSessionId(session),
                book=BookId(book),
                language=stored_language(language),
                named_at=utc(at),
                started_at=utc(started_at),
                day=day,
            )
            for word, text, way, session, book, language, at, started_at, day in rows
        ]

    @override
    async def askings(self, reader: AccountId) -> Sequence[Asking]:
        statement = (
            select(
                question_word,
                session_key,
                session_started_at,
                session_day,
                question_right,
                answer_option,
            )
            .join_from(
                reading_sessions, reading_session_assessments, checked_session == session_key
            )
            .join(questions, question_assessment == checked_id)
            # A word of a deleted book is gone, and the question about it stays.
            .join(unknown_words, question_word == word_id)
            .join(answers, answer_question == question_key, isouter=True)
            .where(session_reader == reader)
        )
        rows = await self.connection.execute(statement)
        found = [
            Asking(
                UnknownWordId(word),
                ReadingSessionId(session),
                utc(started_at),
                day,
                chosen_right(option, right),
            )
            for word, session, started_at, day, right, option in rows
        ]
        return [*found, *await self._askings_of_challenges(reader)]

    async def _askings_of_challenges(self, reader: AccountId) -> Sequence[Asking]:
        """The answered questions of the challenges of the reader, about words that are stored."""
        statement = (
            select(quizzed_word, challenge_id, choice_answered_at, quizzed_right, choice_option)
            .join_from(challenges, challenge_questions, quizzed_challenge == challenge_id)
            .join(unknown_words, quizzed_word == word_id)
            .join(challenge_question_answers, choice_question == quizzed_id)
            .where(challenge_reader == reader)
        )
        rows = await self.connection.execute(statement)
        return [
            Asking(
                UnknownWordId(word),
                ChallengeId(challenge),
                utc(answered_at),
                utc(answered_at).date(),
                option == right,
            )
            for word, challenge, answered_at, right, option in rows
        ]

    @override
    async def explanations(
        self, words: Sequence[UnknownWordId]
    ) -> Mapping[UnknownWordId, Explanation]:
        statement = select(
            explained_word,
            explanation_text,
            explanation_quote,
            explanation_page,
            explanation_near_match,
        ).where(explained_word.in_(words))
        rows = await self.connection.execute(statement)
        return {
            UnknownWordId(word): Explanation(UnknownWordId(word), text, quote, page, near)
            for word, text, quote, page, near in rows
        }

    @override
    async def questions_of(
        self, words: Sequence[UnknownWordId]
    ) -> Mapping[UnknownWordId, Question]:
        statement = (
            select(*question_columns)
            .join_from(unknown_words, reading_session_assessments, checked_session == word_session)
            .join(
                questions,
                (question_assessment == checked_id) & (question_word == word_id),
            )
            .where(word_id.in_(words))
        )
        rows = await self.connection.execute(statement)
        found = [question_of((*row,)) for row in rows]
        return {question.word: question for question in found if question.word is not None}

    @override
    async def asked_in(self, session: ReadingSessionId) -> Mapping[UnknownWordId, AskedWord]:
        asked = (
            select(question_word)
            .join_from(reading_session_assessments, questions, question_assessment == checked_id)
            .where(checked_session == session)
        )
        return await self._asked_words(word_id.in_(asked))

    @override
    async def named(self, words: Sequence[UnknownWordId]) -> Mapping[UnknownWordId, AskedWord]:
        return await self._asked_words(word_id.in_(words))

    async def _asked_words(self, wanted: ColumnElement[bool]) -> Mapping[UnknownWordId, AskedWord]:
        statement = (
            select(word_id, printed_word, session_key, session_book, explanation_text)
            .join_from(unknown_words, reading_sessions, word_session == session_key)
            .join(word_explanations, explained_word == word_id, isouter=True)
            .where(wanted)
        )
        rows = await self.connection.execute(statement)
        return {
            UnknownWordId(word): AskedWord(
                UnknownWordId(word),
                text,
                ReadingSessionId(named_in),
                BookId(book),
                explanation,
            )
            for word, text, named_in, book, explanation in rows
        }


def kind_of_challenge(stored: str) -> ChallengeKind:
    kind = kind_named(stored)
    if kind is None:
        raise ValueError(f"the database holds an unknown kind of challenge: {stored}")
    return kind


def choice_of(stored: str) -> ChallengeChoice:
    choice = choice_named(stored)
    if choice is None:
        raise ValueError(f"the database holds an unknown answer to a challenge: {stored}")
    return choice


offer_columns = (
    challenge_id,
    challenge_reader,
    challenge_kind,
    challenge_offered_at,
    challenge_offered_on,
    challenge_target,
    challenge_usual,
    challenge_book,
)


type StoredOffer = tuple[UUID, UUID, str, datetime, date, int, int | None, UUID | None]
# The three are None together, from the outer join of an offer without an answer.
type StoredReply = tuple[str | None, datetime | None, date | None]
type StoredChallengeQuestion = tuple[
    UUID, UUID, str, str, str, str, int, str, int | None, UUID | None
]


def offer_of(stored: StoredOffer) -> ChallengeOffer:
    identifier, reader, kind, offered_at, offered_on, target, usual, book = stored
    return ChallengeOffer(
        ChallengeId(identifier),
        AccountId(reader),
        kind_of_challenge(kind),
        utc(offered_at),
        offered_on,
        target,
        usual,
        None if book is None else BookId(book),
    )


def replies_of(stored: StoredReply) -> tuple[ChallengeAnswer, ...]:
    """The answer of a row, or nothing for an offer without one."""
    choice, answered_at, day = stored
    if choice is None or answered_at is None or day is None:
        return ()
    return (ChallengeAnswer(choice_of(choice), utc(answered_at), day),)


@dataclass(frozen=True, slots=True)
class PostgresChallenges(Challenges):
    connection: AsyncConnection

    @override
    async def add(self, offer: ChallengeOffer, questions: Sequence[Question]) -> bool:
        statement = (
            insert(challenges)
            .values(
                {
                    challenge_id: offer.id,
                    challenge_reader: offer.account,
                    challenge_kind: offer.kind,
                    challenge_offered_at: offer.offered_at,
                    challenge_offered_on: offer.offered_on,
                    challenge_target: offer.target,
                    challenge_usual: offer.usual,
                    challenge_book: offer.book,
                }
            )
            .on_conflict_do_nothing(index_elements=[challenge_reader, challenge_offered_on])
            .returning(challenge_id)
        )
        if (await self.connection.execute(statement)).first() is None:
            return False
        if questions:
            rows = [
                {
                    quizzed_id.name: question.id,
                    quizzed_challenge.name: offer.id,
                    quizzed_position.name: position,
                    quizzed_text.name: question.text,
                    quizzed_first.name: question.options[0],
                    quizzed_second.name: question.options[1],
                    quizzed_third.name: question.options[2],
                    quizzed_right.name: question.right,
                    quizzed_quote.name: question.quote,
                    quizzed_page.name: question.page,
                    quizzed_word.name: question.word,
                }
                for position, question in enumerate(questions)
            ]
            _ = await self.connection.execute(insert(challenge_questions), rows)
        return True

    async def _stored(self, wanted: ColumnElement[bool]) -> Sequence[StoredChallenge]:
        """The offers with their answers, the earliest offer first, in one query."""
        statement = (
            select(*offer_columns, reply_choice, reply_answered_at, reply_day)
            .join_from(challenges, challenge_answers, reply_challenge == challenge_id, isouter=True)
            .where(wanted)
            .order_by(challenge_offered_at, challenge_id, reply_answered_at)
        )
        found: dict[ChallengeId, StoredChallenge] = {}
        for row in await self.connection.execute(statement):
            offered: StoredOffer = row[:8]
            offer = offer_of(offered)
            stored = found.get(offer.id) or StoredChallenge(offer)
            replied: StoredReply = row[8:]
            found[offer.id] = replace(stored, answers=(*stored.answers, *replies_of(replied)))
        return list(found.values())

    @override
    async def newest(self, account: AccountId) -> StoredChallenge | None:
        last = (
            select(challenge_id)
            .where(challenge_reader == account)
            .order_by(challenge_offered_at.desc(), challenge_id.desc())
            .limit(1)
            .scalar_subquery()
        )
        return next(iter(await self._stored(challenge_id == last)), None)

    @override
    async def of_reader(self, account: AccountId) -> Sequence[StoredChallenge]:
        return await self._stored(challenge_reader == account)

    @override
    async def get(self, challenge: ChallengeId) -> StoredChallenge | None:
        # The hold comes first, so the answers are read after those of the holder before.
        hold = select(challenge_id).where(challenge_id == challenge).with_for_update()
        _ = await self.connection.execute(hold)
        return next(iter(await self._stored(challenge_id == challenge)), None)

    @override
    async def questions_of(
        self, challenges: Sequence[ChallengeId]
    ) -> Mapping[ChallengeId, Sequence[ChallengeQuestion]]:
        statement = (
            select(
                quizzed_challenge,
                quizzed_id,
                quizzed_text,
                quizzed_first,
                quizzed_second,
                quizzed_third,
                quizzed_right,
                quizzed_quote,
                quizzed_page,
                quizzed_word,
                choice_option,
                choice_answered_at,
            )
            .join_from(
                challenge_questions,
                challenge_question_answers,
                choice_question == quizzed_id,
                isouter=True,
            )
            .where(quizzed_challenge.in_(challenges))
            .order_by(quizzed_challenge, quizzed_position)
        )
        found: defaultdict[ChallengeId, list[ChallengeQuestion]] = defaultdict(list)
        for row in await self.connection.execute(statement):
            asked: StoredChallengeQuestion = row[:10]
            chosen: tuple[int | None, datetime | None] = row[10:]
            challenge, identifier, text, first, second, third, right, quote, page, word = asked
            option, answered_at = chosen
            question = question_of(
                (identifier, text, first, second, third, right, quote, page, "word", word)
            )
            answer = (
                None
                if option is None or answered_at is None
                else Answer(question.id, option, utc(answered_at))
            )
            found[ChallengeId(challenge)].append(ChallengeQuestion(question, answer))
        return dict(found)

    @override
    async def add_answer(self, challenge: ChallengeId, answer: ChallengeAnswer) -> None:
        statement = insert(challenge_answers).values(
            {
                reply_challenge: challenge,
                reply_choice: answer.choice,
                reply_answered_at: answer.answered_at,
                reply_day: answer.day,
            }
        )
        _ = await self.connection.execute(statement)

    @override
    async def add_question_answer(self, answer: Answer) -> None:
        statement = (
            insert(challenge_question_answers)
            .values(
                {
                    choice_question: answer.question,
                    choice_option: answer.option,
                    choice_answered_at: answer.answered_at,
                }
            )
            .on_conflict_do_nothing(index_elements=[choice_question])
        )
        _ = await self.connection.execute(statement)


@dataclass(frozen=True, slots=True)
class PostgresPurchases(Purchases):
    connection: AsyncConnection

    @override
    async def of_account(self, account: AccountId) -> Sequence[ThemePurchase]:
        statement = (
            select(purchase_theme, purchase_price, purchase_bought_at)
            .where(purchase_account == account)
            .order_by(purchase_bought_at, purchase_theme)
        )
        rows = (await self.connection.execute(statement)).all()
        return [
            ThemePurchase(account, theme_stored(theme), price, utc(bought_at))
            for theme, price, bought_at in rows
        ]

    @override
    async def hold(self, account: AccountId) -> None:
        _ = await self.connection.execute(
            select(account_id).where(account_id == account).with_for_update()
        )

    @override
    async def add(self, purchase: ThemePurchase) -> None:
        statement = insert(theme_purchases).values(
            {
                purchase_account: purchase.account,
                purchase_theme: purchase.theme,
                purchase_price: purchase.price,
                purchase_bought_at: purchase.bought_at,
            }
        )
        _ = await self.connection.execute(statement)


def media_type_stored(stored: str) -> PhotoMediaType:
    match stored:
        case "image/jpeg" | "image/png" | "image/webp":
            return stored
        case _:
            raise ValueError(f"the database holds a photo of an unknown media type: {stored}")


def raw_answer_kind_of(stored: str) -> RawAnswerKind:
    match stored:
        case "page_reading" | "underlines" | "assessment":
            return stored
        case _:
            raise ValueError(f"the database holds a raw answer of an unknown kind: {stored}")


def age_if_any(stored: object) -> int | None:
    if stored is None or isinstance(stored, int):
        return stored
    raise ValueError("unknown age")


LOOKED_UP = TypeAdapter(tuple[LookedUp, ...])


def told_stored(
    language: str | None, youngest: int | None, oldest: int | None, dictionary: object
) -> ToldToModel | None:
    if language is None or youngest is None:
        return None
    looked_up = None if dictionary is None else LOOKED_UP.validate_python(dictionary)
    return ToldToModel(stored_language(language), youngest, oldest, looked_up)


def looked_up_stored(told: ToldToModel | None) -> object:
    if told is None or told.dictionary is None:
        return None
    return [asdict(each) for each in told.dictionary]


@dataclass(frozen=True, slots=True)
class PostgresDictionaryEntries(DictionaryEntries):
    connection: AsyncConnection

    @override
    async def of(
        self, dictionary: str, language: Language, words: Sequence[str], since: datetime
    ) -> Mapping[str, DictionaryEntry | None]:
        if not words:
            return {}
        statement = select(entry_word, entry_text, entry_sources).where(
            entry_dictionary == dictionary,
            entry_language == language,
            entry_word.in_(words),
            entry_looked_up_at > since,
        )
        return {
            word: None if text is None else DictionaryEntry(text, tuple(sources))
            for word, text, sources in (await self.connection.execute(statement)).all()
        }

    @override
    async def store(
        self,
        dictionary: str,
        language: Language,
        answers: Mapping[str, DictionaryEntry | None],
        at: datetime,
    ) -> None:
        if not answers:
            return
        # In one order, so that two units of work never wait for each other.
        rows = [
            {
                entry_dictionary.name: dictionary,
                entry_language.name: language,
                entry_word.name: word,
                entry_text.name: None if entry is None else entry.text,
                entry_sources.name: [] if entry is None else list(entry.sources),
                entry_looked_up_at.name: at,
            }
            for word, entry in sorted(answers.items())
        ]
        statement = insert(dictionary_entries).values(rows)
        _ = await self.connection.execute(
            statement.on_conflict_do_update(
                index_elements=[entry_dictionary, entry_language, entry_word],
                set_={
                    column.name: statement.excluded[column.name]
                    for column in (entry_text, entry_sources, entry_looked_up_at)
                },
            )
        )

    @override
    async def forget_before(self, moment: datetime) -> None:
        _ = await self.connection.execute(
            delete(dictionary_entries).where(entry_looked_up_at <= moment)
        )

    @override
    async def forget_all(self) -> None:
        _ = await self.connection.execute(delete(dictionary_entries))


@dataclass(frozen=True, slots=True)
class PostgresKeptRecords(KeptRecords):
    connection: AsyncConnection

    @override
    async def add_photo(self, photo: KeptPhoto) -> None:
        statement = insert(kept_photos).values(
            {
                kept_scan: photo.scan,
                kept_session: photo.session,
                kept_media_type: photo.photo.media_type,
                kept_content: photo.photo.content,
                kept_at: photo.kept_at,
            }
        )
        _ = await self.connection.execute(statement.on_conflict_do_nothing())

    @override
    async def add_answers(self, answers: Sequence[KeptAnswer]) -> None:
        # The lock on a photo and its deletion take turns.
        about = select(kept_scan, kept_session).where(
            kept_scan.in_([each.scan for each in answers if each.scan is not None])
        )
        locked = await self.connection.execute(about.with_for_update(read=True, key_share=True))
        held = {(scan, session) for scan, session in locked.all()}
        rows = [
            {
                answer_kept_id.name: each.id,
                answer_kept_session.name: each.session,
                answer_kept_scan.name: each.scan,
                answer_kept_kind.name: each.kind,
                # PostgreSQL stores no U+0000 in text.
                answer_kept_text.name: each.raw.text.replace("\0", ""),
                answer_kept_stop_reason.name: each.raw.stop_reason,
                answer_kept_model.name: each.raw.model,
                answer_kept_instructions.name: each.raw.instructions,
                answer_kept_at.name: each.kept_at,
                answer_kept_language.name: None if each.told is None else each.told.own,
                answer_kept_youngest.name: None if each.told is None else each.told.youngest,
                answer_kept_oldest.name: None if each.told is None else each.told.oldest,
                answer_kept_dictionary.name: looked_up_stored(each.told),
            }
            for each in answers
            if each.scan is None or (each.scan, each.session) in held
        ]
        if rows:
            _ = await self.connection.execute(insert(raw_answers), rows)

    async def delete_kept(
        self, of_photos: ColumnElement[bool], other_answers: ColumnElement[bool]
    ) -> Forgotten:
        """Delete these photos with their answers, and the other answers."""
        # Every deletion locks the photos first, so that two of them never wait for each other.
        locked = select(kept_scan).where(of_photos).with_for_update()
        found = (await self.connection.execute(locked)).scalars().all()
        answers = (
            delete(raw_answers)
            .where(or_(answer_kept_scan.in_(found), other_answers))
            .returning(answer_kept_id)
        )
        removed = (await self.connection.execute(answers)).all()
        _ = await self.connection.execute(delete(kept_photos).where(kept_scan.in_(found)))
        return Forgotten(photos=len(found), answers=len(removed))

    @override
    async def forget_photo(self, session: ReadingSessionId, scan: ScanId) -> None:
        _ = await self.delete_kept(
            and_(kept_scan == scan, kept_session == session),
            and_(answer_kept_session == session, answer_kept_scan.is_(None)),
        )

    @override
    async def forget_before(self, moment: datetime) -> Forgotten:
        return await self.delete_kept(
            kept_at <= moment, and_(answer_kept_scan.is_(None), answer_kept_at <= moment)
        )

    @override
    async def forget_all(self) -> Forgotten:
        return await self.delete_kept(true(), true())

    @override
    async def sessions(self) -> Sequence[ReadingSessionId]:
        statement = union(select(kept_session), select(answer_kept_session))
        found = (await self.connection.execute(statement)).scalars()
        return sorted(ReadingSessionId(each) for each in found)

    @override
    async def of_session(self, session: ReadingSessionId) -> KeptOfSession:
        photos = (
            select(kept_scan, kept_media_type, kept_at)
            .where(kept_session == session)
            .order_by(kept_at, kept_scan)
        )
        answers = (
            select(
                answer_kept_id,
                answer_kept_scan,
                answer_kept_kind,
                answer_kept_text,
                answer_kept_stop_reason,
                answer_kept_model,
                answer_kept_instructions,
                answer_kept_at,
                answer_kept_language,
                answer_kept_youngest,
                answer_kept_oldest,
                answer_kept_dictionary,
            )
            .where(answer_kept_session == session)
            .order_by(answer_kept_at, answer_kept_id)
        )
        listed = [
            ListedPhoto(ScanId(scan), media_type_stored(media_type), utc(moment))
            for scan, media_type, moment in (await self.connection.execute(photos)).all()
        ]
        kept: list[KeptAnswer] = []
        for row in (await self.connection.execute(answers)).all():
            identifier, scan, kind, text, stop_reason, model, instructions, moment = row[:8]
            language, youngest = row[8:10]
            # A row types its first ten columns only.
            oldest = age_if_any(row[10])
            kept.append(
                KeptAnswer(
                    id=identifier,
                    session=session,
                    scan=scan_id_if_any(scan),
                    kind=raw_answer_kind_of(kind),
                    raw=RawAnswer(text, stop_reason, model, instructions),
                    kept_at=utc(moment),
                    told=told_stored(language, youngest, oldest, row[11]),
                )
            )
        return KeptOfSession(listed, kept)

    @override
    async def photo(self, scan: ScanId) -> KeptPhoto | None:
        statement = select(kept_session, kept_media_type, kept_content, kept_at).where(
            kept_scan == scan
        )
        row = (await self.connection.execute(statement)).one_or_none()
        if row is None:
            return None
        session, media_type, content, moment = row
        photo = Photo(content, media_type_stored(media_type))
        return KeptPhoto(scan, ReadingSessionId(session), photo, utc(moment))


@dataclass(frozen=True, slots=True)
class PostgresUnitOfWork(UnitOfWork):
    connection: AsyncConnection

    @property
    @override
    def accounts(self) -> Accounts:
        return PostgresAccounts(self.connection)

    @property
    @override
    def books(self) -> Books:
        return PostgresBooks(self.connection)

    @property
    @override
    def reading_sessions(self) -> ReadingSessions:
        return PostgresReadingSessions(self.connection)

    @property
    @override
    def assessments(self) -> Assessments:
        return PostgresAssessments(self.connection)

    @property
    @override
    def pages(self) -> Pages:
        return PostgresPages(self.connection)

    @property
    @override
    def page_breaks(self) -> PageBreaks:
        return PostgresPageBreaks(self.connection)

    @property
    @override
    def story_notes(self) -> StoryNotes:
        return PostgresStoryNotes(self.connection)

    @property
    @override
    def retellings(self) -> Retellings:
        return PostgresRetellings(self.connection)

    @property
    @override
    def unknown_words(self) -> UnknownWords:
        return PostgresUnknownWords(self.connection)

    @property
    @override
    def dictionary_entries(self) -> DictionaryEntries:
        return PostgresDictionaryEntries(self.connection)

    @property
    @override
    def challenges(self) -> Challenges:
        return PostgresChallenges(self.connection)

    @property
    @override
    def purchases(self) -> Purchases:
        return PostgresPurchases(self.connection)

    @property
    @override
    def kept(self) -> KeptRecords:
        return PostgresKeptRecords(self.connection)


@dataclass(frozen=True, slots=True)
class PostgresDatabase(Database):
    engine: AsyncEngine

    @override
    @asynccontextmanager
    async def begin(self) -> AsyncGenerator[UnitOfWork]:
        async with self.engine.begin() as connection:
            yield PostgresUnitOfWork(connection)

    @override
    async def reachable(self) -> bool:
        try:
            async with (
                asyncio.timeout(REACHABLE_TIME_LIMIT.total_seconds()),
                self.engine.connect() as connection,
            ):
                _ = await connection.execute(select(1))
        except (TimeoutError, PoolTimeoutError, OperationalError, InterfaceError) as error:
            logger.warning("database_unreachable", cause=error)
            return False
        return True
