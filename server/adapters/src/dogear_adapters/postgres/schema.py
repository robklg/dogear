"""The tables of the core server.

Each column is a typed name, so a query is checked against the schema by the
type checker. A migration under ``migrations`` creates what is declared here;
a contract test fails when the two differ.

Facts are inserted once. The state of a reading session follows from its
rows: no stop means reading, a stop without a summary or a hand-in means
awaiting summary, a summary or a hand-in means completed.
"""

from datetime import date, datetime
from uuid import UUID

from sqlalchemy import (
    Boolean,
    CheckConstraint,
    Column,
    Date,
    DateTime,
    ForeignKey,
    Index,
    Integer,
    LargeBinary,
    MetaData,
    Table,
    Text,
    UniqueConstraint,
    Uuid,
    text,
)
from sqlalchemy.dialects.postgresql import ARRAY, JSONB

metadata = MetaData(
    naming_convention={
        "pk": "%(table_name)s_pkey",
        "uq": "%(table_name)s_%(column_0_name)s_key",
        "fk": "%(table_name)s_%(column_0_name)s_fkey",
        "ck": "%(table_name)s_%(constraint_name)s_check",
    }
)

account_id: Column[UUID] = Column("id", Uuid, primary_key=True)
account_name: Column[str] = Column("name", Text, nullable=False)
# The name in lower case: two accounts cannot differ in case only.
account_name_key: Column[str] = Column("name_key", Text, nullable=False, unique=True)
account_role: Column[str] = Column("role", Text, nullable=False)
account_password_hash: Column[str] = Column("password_hash", Text, nullable=False)
account_birth_date: Column[date | None] = Column("birth_date", Date, nullable=True)
account_given_tier: Column[str | None] = Column("given_tier", Text, nullable=True)
account_app_language: Column[str | None] = Column("app_language", Text, nullable=True)
# Goals and a theme have no check: the domain holds each list, so a new entry
# needs no migration.
account_goals: Column[list[str]] = Column(
    "goals", ARRAY[str](Text), nullable=False, server_default=text("'{}'")
)
account_theme: Column[str | None] = Column("theme", Text, nullable=True)
accounts = Table(
    "accounts",
    metadata,
    account_id,
    account_name,
    account_name_key,
    account_role,
    account_password_hash,
    account_birth_date,
    account_given_tier,
    account_app_language,
    account_goals,
    account_theme,
    CheckConstraint("role IN ('reader', 'parent')", name="role"),
    CheckConstraint("given_tier IN ('starter', 'explorer', 'navigator')", name="given_tier"),
    CheckConstraint("app_language ~ '^[a-z]{2}$'", name="app_language_format"),
)

# The book languages of an account, in order. The database checks the format
# of a code; the domain checks that the language exists.
LANGUAGE_FORMAT = "language ~ '^[a-z]{2}$'"
book_language_account: Column[UUID] = Column("account_id", ForeignKey(account_id), primary_key=True)
book_language_position: Column[int] = Column("position", Integer, primary_key=True)
account_language: Column[str] = Column("language", Text, nullable=False)
account_book_languages = Table(
    "account_book_languages",
    metadata,
    book_language_account,
    book_language_position,
    account_language,
    CheckConstraint("position BETWEEN 0 AND 9", name="position_range"),
    CheckConstraint(LANGUAGE_FORMAT, name="language_format"),
    UniqueConstraint(book_language_account, account_language),
)

sign_in_digest: Column[bytes] = Column("token_digest", LargeBinary, primary_key=True)
sign_in_account: Column[UUID] = Column("account_id", ForeignKey(account_id), nullable=False)
sign_in_expires_at: Column[datetime] = Column("expires_at", DateTime(timezone=True), nullable=False)
sign_ins = Table("sign_ins", metadata, sign_in_digest, sign_in_account, sign_in_expires_at)

book_id: Column[UUID] = Column("id", Uuid, primary_key=True)
book_title: Column[str] = Column("title", Text, nullable=False)
book_language: Column[str] = Column("language", Text, nullable=False)
book_page_count: Column[int | None] = Column("page_count", Integer, nullable=True)
book_author: Column[str | None] = Column("author", Text, nullable=True)
book_added_at: Column[datetime] = Column("added_at", DateTime(timezone=True), nullable=False)
books = Table(
    "books",
    metadata,
    book_id,
    book_title,
    book_language,
    book_author,
    book_page_count,
    book_added_at,
    CheckConstraint(LANGUAGE_FORMAT, name="language_format"),
)

# The cover of a book, apart from it: listing books never reads the picture.
cover_book: Column[UUID] = Column("book_id", ForeignKey(book_id), primary_key=True)
cover_image: Column[bytes] = Column("image", LargeBinary, nullable=False)
book_covers = Table("book_covers", metadata, cover_book, cover_image)

# The accounts that a book belongs to. One that was added before books had owners has several.
owner_account: Column[UUID] = Column("account_id", ForeignKey(account_id), primary_key=True)
owner_book: Column[UUID] = Column("book_id", ForeignKey(book_id), primary_key=True)
account_books = Table("account_books", metadata, owner_account, owner_book)

session_id: Column[UUID] = Column("id", Uuid, primary_key=True)
session_reader: Column[UUID] = Column("reader_id", ForeignKey(account_id), nullable=False)
session_book: Column[UUID] = Column("book_id", ForeignKey(book_id), nullable=False)
session_started_at: Column[datetime] = Column("started_at", DateTime(timezone=True), nullable=False)
session_stopped_at: Column[datetime | None] = Column(
    "stopped_at", DateTime(timezone=True), nullable=True
)
session_completed_at: Column[datetime | None] = Column(
    "completed_without_summary_at", DateTime(timezone=True), nullable=True
)
session_goals: Column[list[str]] = Column(
    "goals", ARRAY[str](Text), nullable=False, server_default=text("'{}'")
)
# No default: a reading session from before days were kept has none.
session_day: Column[date | None] = Column("day", Date, nullable=True)
reading_sessions = Table(
    "reading_sessions",
    metadata,
    session_id,
    session_reader,
    session_book,
    session_started_at,
    session_stopped_at,
    session_completed_at,
    session_goals,
    session_day,
    CheckConstraint("stopped_at >= started_at", name="moments_in_order"),
)

# The pauses between the reading intervals of a reading session, in the order of their places.
pause_session: Column[UUID] = Column("reading_session_id", ForeignKey(session_id), primary_key=True)
pause_place: Column[int] = Column("place", Integer, primary_key=True, autoincrement=False)
pause_stopped_at: Column[datetime] = Column("stopped_at", DateTime(timezone=True), nullable=False)
pause_resumed_at: Column[datetime] = Column("resumed_at", DateTime(timezone=True), nullable=False)
# The day of the reading interval that starts at the resume.
pause_day: Column[date | None] = Column("day", Date, nullable=True)
reading_pauses = Table(
    "reading_pauses",
    metadata,
    pause_session,
    pause_place,
    pause_stopped_at,
    pause_resumed_at,
    pause_day,
    CheckConstraint("resumed_at >= stopped_at", name="moments_in_order"),
)

# The identifiers of reading sessions that their readers discarded: none of them starts again.
discarded_session: Column[UUID] = Column("reading_session_id", Uuid, primary_key=True)
discarded_reading_sessions = Table("discarded_reading_sessions", metadata, discarded_session)

summary_id: Column[UUID] = Column("id", Uuid, primary_key=True)
summary_session: Column[UUID] = Column(
    "reading_session_id", ForeignKey(session_id), nullable=False, unique=True
)
summary_text: Column[str] = Column("text", Text, nullable=False)
summary_written_at: Column[datetime] = Column("written_at", DateTime(timezone=True), nullable=False)
summaries = Table(
    "summaries", metadata, summary_id, summary_session, summary_text, summary_written_at
)

stated_session: Column[UUID] = Column(
    "reading_session_id", ForeignKey(session_id), primary_key=True
)
stated_minutes: Column[int] = Column("minutes", Integer, nullable=False)
stated_at: Column[datetime] = Column("stated_at", DateTime(timezone=True), nullable=False)
stated_reading_times = Table(
    "stated_reading_times",
    metadata,
    stated_session,
    stated_minutes,
    stated_at,
    CheckConstraint("minutes > 0", name="minutes_above_zero"),
)

# The scores of an earlier version, and its pending ones further down. They are
# kept and no longer read (MIG-002).
assessment_id: Column[UUID] = Column("id", Uuid, primary_key=True)
assessment_summary: Column[UUID] = Column(
    "summary_id", ForeignKey(summary_id), nullable=False, unique=True
)
assessment_score: Column[int] = Column("score", Integer, nullable=False)
assessment_model: Column[str] = Column("model_id", Text, nullable=False)
assessment_rubric: Column[str] = Column("rubric_version", Text, nullable=False)
assessment_assessed_at: Column[datetime] = Column(
    "assessed_at", DateTime(timezone=True), nullable=False
)
assessments = Table(
    "assessments",
    metadata,
    assessment_id,
    assessment_summary,
    assessment_score,
    assessment_model,
    assessment_rubric,
    assessment_assessed_at,
    CheckConstraint("score BETWEEN 0 AND 100", name="score_in_range"),
)

checked_id: Column[UUID] = Column("id", Uuid, primary_key=True)
checked_session: Column[UUID] = Column(
    "reading_session_id", ForeignKey(session_id), nullable=False, unique=True
)
checked_model: Column[str] = Column("model_id", Text, nullable=False)
checked_rubric: Column[str] = Column("rubric_version", Text, nullable=False)
checked_at: Column[datetime] = Column("assessed_at", DateTime(timezone=True), nullable=False)
reading_session_assessments = Table(
    "reading_session_assessments",
    metadata,
    checked_id,
    checked_session,
    checked_model,
    checked_rubric,
    checked_at,
)

finding_assessment: Column[UUID] = Column("assessment_id", ForeignKey(checked_id), primary_key=True)
finding_position: Column[int] = Column("position", Integer, primary_key=True)
finding_kind: Column[str] = Column("kind", Text, nullable=False)
finding_text: Column[str] = Column("text", Text, nullable=False)
finding_summary_quote: Column[str] = Column("summary_quote", Text, nullable=False)
finding_passage_quote: Column[str] = Column("passage_quote", Text, nullable=False)
# Whether the passage quote is in the passage.
finding_quoted: Column[bool] = Column(
    "quoted", Boolean, nullable=False, server_default=text("false")
)
# Absent where the quote is not in the passage, or its page has no number.
finding_page: Column[int | None] = Column("page", Integer, nullable=True)
assessment_findings = Table(
    "assessment_findings",
    metadata,
    finding_assessment,
    finding_position,
    finding_kind,
    finding_text,
    finding_summary_quote,
    finding_passage_quote,
    finding_quoted,
    finding_page,
    CheckConstraint("kind IN ('misunderstanding', 'missing')", name="kind"),
)

question_id: Column[UUID] = Column("id", Uuid, primary_key=True)
question_assessment: Column[UUID] = Column("assessment_id", ForeignKey(checked_id), nullable=False)
question_position: Column[int] = Column("position", Integer, nullable=False)
question_text: Column[str] = Column("text", Text, nullable=False)
question_first: Column[str] = Column("first_option", Text, nullable=False)
question_second: Column[str] = Column("second_option", Text, nullable=False)
question_third: Column[str] = Column("third_option", Text, nullable=False)
question_right: Column[int] = Column("right_option", Integer, nullable=False)
question_quote: Column[str] = Column("quote", Text, nullable=False)
# Absent where the page of the quote has no number.
question_page: Column[int | None] = Column("page", Integer, nullable=True)
# The database checks no list of kinds: the domain holds it.
question_kind: Column[str] = Column("kind", Text, nullable=False, server_default=text("'basic'"))
# The word that a word question asks about. It may be deleted, so it is no foreign key.
question_word: Column[UUID] = Column("unknown_word_id", Uuid, nullable=True)
questions = Table(
    "questions",
    metadata,
    question_id,
    question_assessment,
    question_position,
    question_text,
    question_first,
    question_second,
    question_third,
    question_right,
    question_quote,
    question_page,
    question_kind,
    question_word,
    UniqueConstraint("assessment_id", "position"),
    CheckConstraint("right_option BETWEEN 0 AND 2", name="right_option_in_range"),
)

answer_question: Column[UUID] = Column("question_id", ForeignKey(question_id), primary_key=True)
answer_option: Column[int] = Column("chosen_option", Integer, nullable=False)
answer_answered_at: Column[datetime] = Column(
    "answered_at", DateTime(timezone=True), nullable=False
)
answers = Table(
    "answers",
    metadata,
    answer_question,
    answer_option,
    answer_answered_at,
    CheckConstraint("chosen_option BETWEEN 0 AND 2", name="chosen_option_in_range"),
)

# A row exists while the assessment of a reading session is outstanding.
due_session: Column[UUID] = Column("reading_session_id", ForeignKey(session_id), primary_key=True)
due_at: Column[datetime] = Column("due_at", DateTime(timezone=True), nullable=False)
due_attempts: Column[int] = Column("attempts", Integer, nullable=False)
# Absent until a device tells that the pages are complete.
due_language: Column[str | None] = Column("language", Text, nullable=True)
pending_reading_session_assessments = Table(
    "pending_reading_session_assessments",
    metadata,
    due_session,
    due_at,
    due_attempts,
    due_language,
    CheckConstraint("language ~ '^[a-z]{2}$'", name="language_format"),
)

scan_id: Column[UUID] = Column("id", Uuid, primary_key=True)
scan_session: Column[UUID] = Column("reading_session_id", ForeignKey(session_id), nullable=False)
scan_taken_at: Column[datetime] = Column("taken_at", DateTime(timezone=True), nullable=False)
scan_model: Column[str] = Column("model_id", Text, nullable=False)
# Absent while the reading session has no summary, and where an earlier version took the summary.
scan_handed_in_at: Column[datetime | None] = Column(
    "handed_in_at", DateTime(timezone=True), nullable=True
)
# The photo that this one was taken in place of. It may be missing, so it is no foreign key.
scan_retake_of: Column[UUID] = Column("retake_of", Uuid, nullable=True)
# The words of its pages that a model saw a line under.
scan_underlined: Column[list[str]] = Column(
    "underlined", ARRAY[str](Text), nullable=False, server_default=text("'{}'")
)
scans = Table(
    "scans",
    metadata,
    scan_id,
    scan_session,
    scan_taken_at,
    scan_model,
    scan_handed_in_at,
    scan_retake_of,
    scan_underlined,
    Index("scans_reading_session_id_idx", scan_session),
)

# A row exists for each reading session in which the reader looked for unknown words.
named_session: Column[UUID] = Column("reading_session_id", ForeignKey(session_id), primary_key=True)
named_at: Column[datetime] = Column("named_at", DateTime(timezone=True), nullable=False)
named_words = Table("named_words", metadata, named_session, named_at)

word_id: Column[UUID] = Column("id", Uuid, primary_key=True)
word_session: Column[UUID] = Column("reading_session_id", ForeignKey(named_session), nullable=False)
word_position: Column[int] = Column("position", Integer, nullable=False)
word_text: Column[str] = Column("text", Text, nullable=False)
word_way: Column[str] = Column("way", Text, nullable=False)
unknown_words = Table(
    "unknown_words",
    metadata,
    word_id,
    word_session,
    word_position,
    word_text,
    word_way,
    UniqueConstraint("reading_session_id", "position"),
)

explained_word: Column[UUID] = Column("word_id", ForeignKey(word_id), primary_key=True)
explanation_text: Column[str] = Column("explanation", Text, nullable=False)
explanation_quote: Column[str] = Column("quote", Text, nullable=False)
# Absent where the page of the quote has no number.
explanation_page: Column[int | None] = Column("page", Integer, nullable=True)
# The word as the book prints it, where the typed word was taken as it.
explanation_near_match: Column[str | None] = Column("near_match", Text, nullable=True)
word_explanations = Table(
    "word_explanations",
    metadata,
    explained_word,
    explanation_text,
    explanation_quote,
    explanation_page,
    explanation_near_match,
)

# A challenge as it was offered. The database checks no list of kinds: the domain holds it.
challenge_id: Column[UUID] = Column("id", Uuid, primary_key=True)
challenge_reader: Column[UUID] = Column("reader_id", ForeignKey(account_id), nullable=False)
challenge_kind: Column[str] = Column("kind", Text, nullable=False)
challenge_offered_at: Column[datetime] = Column(
    "offered_at", DateTime(timezone=True), nullable=False
)
challenge_offered_on: Column[date] = Column("offered_on", Date, nullable=False)
challenge_target: Column[int] = Column("target", Integer, nullable=False)
challenge_usual: Column[int | None] = Column("usual", Integer, nullable=True)
# The book can be deleted, so it is no foreign key.
challenge_book: Column[UUID] = Column("book_id", Uuid, nullable=True)
challenges = Table(
    "challenges",
    metadata,
    challenge_id,
    challenge_reader,
    challenge_kind,
    challenge_offered_at,
    challenge_offered_on,
    challenge_target,
    challenge_usual,
    challenge_book,
    UniqueConstraint("reader_id", "offered_on"),
)

reply_challenge: Column[UUID] = Column("challenge_id", ForeignKey(challenge_id), primary_key=True)
reply_answered_at: Column[datetime] = Column(
    "answered_at", DateTime(timezone=True), primary_key=True
)
reply_choice: Column[str] = Column("choice", Text, primary_key=True)
reply_day: Column[date] = Column("day", Date, nullable=False)
challenge_answers = Table(
    "challenge_answers",
    metadata,
    reply_challenge,
    reply_answered_at,
    reply_choice,
    reply_day,
)

# The questions of a check of earlier words, each a copy of a stored word question.
quizzed_id: Column[UUID] = Column("id", Uuid, primary_key=True)
quizzed_challenge: Column[UUID] = Column("challenge_id", ForeignKey(challenge_id), nullable=False)
quizzed_position: Column[int] = Column("position", Integer, nullable=False)
quizzed_text: Column[str] = Column("text", Text, nullable=False)
quizzed_first: Column[str] = Column("first_option", Text, nullable=False)
quizzed_second: Column[str] = Column("second_option", Text, nullable=False)
quizzed_third: Column[str] = Column("third_option", Text, nullable=False)
quizzed_right: Column[int] = Column("right_option", Integer, nullable=False)
quizzed_quote: Column[str] = Column("quote", Text, nullable=False)
quizzed_page: Column[int | None] = Column("page", Integer, nullable=True)
# The word that it asks about. It may be deleted, so it is no foreign key.
quizzed_word: Column[UUID] = Column("unknown_word_id", Uuid, nullable=True)
challenge_questions = Table(
    "challenge_questions",
    metadata,
    quizzed_id,
    quizzed_challenge,
    quizzed_position,
    quizzed_text,
    quizzed_first,
    quizzed_second,
    quizzed_third,
    quizzed_right,
    quizzed_quote,
    quizzed_page,
    quizzed_word,
    UniqueConstraint("challenge_id", "position"),
    CheckConstraint("right_option BETWEEN 0 AND 2", name="right_option_in_range"),
)

choice_question: Column[UUID] = Column("question_id", ForeignKey(quizzed_id), primary_key=True)
choice_option: Column[int] = Column("chosen_option", Integer, nullable=False)
choice_answered_at: Column[datetime] = Column(
    "answered_at", DateTime(timezone=True), nullable=False
)
challenge_question_answers = Table(
    "challenge_question_answers",
    metadata,
    choice_question,
    choice_option,
    choice_answered_at,
    CheckConstraint("chosen_option BETWEEN 0 AND 2", name="chosen_option_in_range"),
)

purchase_account: Column[UUID] = Column("account_id", ForeignKey(account_id), primary_key=True)
purchase_theme: Column[str] = Column("theme", Text, primary_key=True)
purchase_price: Column[int] = Column("price", Integer, nullable=False)
purchase_bought_at: Column[datetime] = Column("bought_at", DateTime(timezone=True), nullable=False)
theme_purchases = Table(
    "theme_purchases",
    metadata,
    purchase_account,
    purchase_theme,
    purchase_price,
    purchase_bought_at,
    CheckConstraint("price > 0", name="price_above_zero"),
)

page_scan: Column[UUID] = Column("scan_id", ForeignKey(scan_id), primary_key=True)
page_position: Column[int] = Column("position", Integer, primary_key=True)
page_number: Column[int | None] = Column("number", Integer, nullable=True)
page_words: Column[int] = Column("words", Integer, nullable=False)
page_digest: Column[str] = Column("digest", Text, nullable=False)
# Absent for a page whose text an earlier version removed.
page_text: Column[str | None] = Column("text", Text, nullable=True)
# Absent for a page that an earlier version stored.
page_framing: Column[str | None] = Column("framing", Text, nullable=True)
page_legibility: Column[str | None] = Column("legibility", Text, nullable=True)
page_orientation: Column[str | None] = Column("orientation", Text, nullable=True)
pages = Table(
    "pages",
    metadata,
    page_scan,
    page_position,
    page_number,
    page_words,
    page_digest,
    page_text,
    page_framing,
    page_legibility,
    page_orientation,
)

# Whether the text runs on from one page to another. The digests outlive the pages that they are of.
break_session: Column[UUID] = Column("reading_session_id", ForeignKey(session_id), primary_key=True)
break_first: Column[str] = Column("first_digest", Text, primary_key=True)
break_second: Column[str] = Column("second_digest", Text, primary_key=True)
break_answer: Column[str] = Column("answer", Text, nullable=False)
break_model: Column[str] = Column("model_id", Text, nullable=False)
break_instructions: Column[str] = Column("instructions_version", Text, nullable=False)
page_breaks = Table(
    "page_breaks",
    metadata,
    break_session,
    break_first,
    break_second,
    break_answer,
    break_model,
    break_instructions,
    CheckConstraint("answer IN ('runs_on', 'does_not', 'unclear')", name="answer"),
)

finished_reader: Column[UUID] = Column("reader_id", ForeignKey(account_id), primary_key=True)
finished_book: Column[UUID] = Column("book_id", ForeignKey(book_id), primary_key=True)
finished_at: Column[datetime] = Column("finished_at", DateTime(timezone=True), primary_key=True)
finished_books = Table("finished_books", metadata, finished_reader, finished_book, finished_at)

# A row exists while the assessment of a summary is outstanding.
pending_summary: Column[UUID] = Column("summary_id", ForeignKey(summary_id), primary_key=True)
pending_due_at: Column[datetime] = Column("due_at", DateTime(timezone=True), nullable=False)
pending_attempts: Column[int] = Column("attempts", Integer, nullable=False)
pending_assessments = Table(
    "pending_assessments", metadata, pending_summary, pending_due_at, pending_attempts
)

# A row exists while the story notes of a reading session are to be written.
notes_due_session: Column[UUID] = Column(
    "reading_session_id", ForeignKey(session_id), primary_key=True
)
# A new one for each change of the photos: an answer for older photos is not stored.
notes_due_change: Column[UUID] = Column("change_id", Uuid, nullable=False)
notes_due_at: Column[datetime] = Column("due_at", DateTime(timezone=True), nullable=False)
notes_due_attempts: Column[int] = Column("attempts", Integer, nullable=False)
pending_story_notes = Table(
    "pending_story_notes",
    metadata,
    notes_due_session,
    notes_due_change,
    notes_due_at,
    notes_due_attempts,
)

note_set_session: Column[UUID] = Column(
    "reading_session_id", ForeignKey(session_id), primary_key=True
)
note_set_model: Column[str] = Column("model_id", Text, nullable=False)
note_set_instructions: Column[str] = Column("instructions_version", Text, nullable=False)
story_note_sets = Table(
    "story_note_sets", metadata, note_set_session, note_set_model, note_set_instructions
)

note_session: Column[UUID] = Column(
    "reading_session_id", ForeignKey(note_set_session), primary_key=True
)
note_position: Column[int] = Column("position", Integer, primary_key=True)
note_kind: Column[str] = Column("kind", Text, nullable=False)
# Who the character is; absent for the other kinds.
note_who: Column[str | None] = Column("who", Text, nullable=True)
note_what: Column[str] = Column("what", Text, nullable=False)
# The reason of an event; absent for the other kinds.
note_why: Column[str | None] = Column("why", Text, nullable=True)
note_quote: Column[str] = Column("quote", Text, nullable=False)
note_quoted: Column[bool] = Column("quoted", Boolean, nullable=False)
note_page: Column[int | None] = Column("page", Integer, nullable=True)
story_notes = Table(
    "story_notes",
    metadata,
    note_session,
    note_position,
    note_kind,
    note_who,
    note_what,
    note_why,
    note_quote,
    note_quoted,
    note_page,
    CheckConstraint("kind IN ('event', 'character', 'open_question')", name="kind"),
)

retelling_session: Column[UUID] = Column(
    "reading_session_id", ForeignKey(note_set_session), primary_key=True
)
retelling_language: Column[str] = Column("language", Text, primary_key=True)
retelling_text: Column[str] = Column("text", Text, nullable=False)
retelling_model: Column[str] = Column("model_id", Text, nullable=False)
retelling_instructions: Column[str] = Column("instructions_version", Text, nullable=False)
retellings = Table(
    "retellings",
    metadata,
    retelling_session,
    retelling_language,
    retelling_text,
    retelling_model,
    retelling_instructions,
    CheckConstraint("language ~ '^[a-z]{2}$'", name="language_format"),
    CheckConstraint("length(text) BETWEEN 1 AND 1000", name="text_length"),
)

# The photos and raw answers that an instance with a retention period keeps.
# A photo on which no page was found has no scan, so the key is no foreign key.
kept_scan: Column[UUID] = Column("scan_id", Uuid, primary_key=True)
kept_session: Column[UUID] = Column("reading_session_id", ForeignKey(session_id), nullable=False)
kept_media_type: Column[str] = Column("media_type", Text, nullable=False)
kept_content: Column[bytes] = Column("photo", LargeBinary, nullable=False)
kept_at: Column[datetime] = Column("kept_at", DateTime(timezone=True), nullable=False)
kept_photos = Table(
    "kept_photos",
    metadata,
    kept_scan,
    kept_session,
    kept_media_type,
    kept_content,
    kept_at,
    Index("kept_photos_reading_session_id_idx", kept_session),
)

answer_kept_id: Column[UUID] = Column("id", Uuid, primary_key=True)
answer_kept_session: Column[UUID] = Column(
    "reading_session_id", ForeignKey(session_id), nullable=False
)
# Absent for an answer about an assessment.
answer_kept_scan: Column[UUID | None] = Column("scan_id", ForeignKey(kept_scan), nullable=True)
# The kind has no check: the application holds the list, so a new one needs no migration.
answer_kept_kind: Column[str] = Column("kind", Text, nullable=False)
answer_kept_text: Column[str] = Column("text", Text, nullable=False)
answer_kept_stop_reason: Column[str] = Column("stop_reason", Text, nullable=False)
answer_kept_model: Column[str] = Column("model_id", Text, nullable=False)
answer_kept_instructions: Column[str] = Column("instructions_version", Text, nullable=False)
answer_kept_at: Column[datetime] = Column("kept_at", DateTime(timezone=True), nullable=False)
# What the model was told of the reader; absent for an answer about a photo.
answer_kept_language: Column[str | None] = Column("own_language", Text, nullable=True)
answer_kept_youngest: Column[int | None] = Column("youngest", Integer, nullable=True)
answer_kept_oldest: Column[int | None] = Column("oldest", Integer, nullable=True)
# What the dictionary answered about the words of an assessment; absent where no lookup was made.
answer_kept_dictionary: Column[object] = Column(
    "dictionary", JSONB(none_as_null=True), nullable=True
)
raw_answers = Table(
    "raw_answers",
    metadata,
    answer_kept_id,
    answer_kept_session,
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
    Index("raw_answers_reading_session_id_idx", answer_kept_session),
)

# What a dictionary answered about a word. It names no reader and no reading session.
entry_dictionary: Column[str] = Column("dictionary", Text, primary_key=True)
entry_language: Column[str] = Column("language", Text, primary_key=True)
entry_word: Column[str] = Column("word", Text, primary_key=True)
# Absent where the dictionary does not hold the word.
entry_text: Column[str | None] = Column("text", Text, nullable=True)
entry_sources: Column[list[str]] = Column(
    "sources", ARRAY[str](Text), nullable=False, server_default=text("'{}'")
)
entry_looked_up_at: Column[datetime] = Column(
    "looked_up_at", DateTime(timezone=True), nullable=False
)
dictionary_entries = Table(
    "dictionary_entries",
    metadata,
    entry_dictionary,
    entry_language,
    entry_word,
    entry_text,
    entry_sources,
    entry_looked_up_at,
)
