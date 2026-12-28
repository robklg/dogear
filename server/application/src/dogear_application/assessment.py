"""Having pending reading sessions assessed by the assessment worker.

A pending assessment is a row in the database, so it survives a restart of
the core server and an outage of the worker.
"""

from collections.abc import Mapping, Sequence
from dataclasses import dataclass, replace
from datetime import date, timedelta
from typing import Literal

from dogear_application import passages
from dogear_application.ports import (
    AssessmentRequest,
    Assessor,
    AssessorRejection,
    Clock,
    Database,
    Dictionary,
    Identifiers,
    Judgement,
    KeptAnswer,
    LookedUp,
    PendingAssessment,
    RawAnswer,
    RawAnswerModels,
    ToldToModel,
    UnitOfWork,
)
from dogear_application.retries import retry_delay
from dogear_derived.near_match import near_match, quote_holds
from dogear_derived.tiers import ages_of, tier_of
from dogear_derived.words import day_of, held_by, to_ask_again
from dogear_domain.assessment import (
    LEAST_INFERENTIAL_QUESTIONS,
    Assessment,
    Explanation,
    Finding,
    OriginRejection,
    Question,
    WordDraft,
    asked_again,
    general_question,
    parse_origin,
    questions_asked,
    quoted_question,
)
from dogear_domain.identifiers import AssessmentId, QuestionId, ReadingSessionId
from dogear_domain.language import Language
from dogear_domain.reading import (
    Completed,
    Page,
    Reading,
    Words,
    printed_words,
    quote_start,
    word_key,
    words_of,
)
from dogear_domain.rejection import Rejected
from dogear_domain.words import ANSWER_KEPT, UnknownWord, looked_up_as

# The longest that the assessment worker may take for one answer.
ATTEMPT_TIME_LIMIT = timedelta(seconds=120)
# An attempt is over before its assessment is due again, so no attempt is made twice at once.
FIRST_RETRY_DELAY = ATTEMPT_TIME_LIMIT + timedelta(seconds=30)
MOST_ATTEMPTS = 5
type Unusable = AssessorRejection | OriginRejection | Literal["assessment_unusable"]


@dataclass(frozen=True, slots=True)
class Assessed:
    session: ReadingSessionId


@dataclass(frozen=True, slots=True)
class Dropped:
    """No page of the reading session has text, so it gets no assessment."""

    session: ReadingSessionId


@dataclass(frozen=True, slots=True)
class Stale:
    """The pages changed while the assessment was made, so the answer is not stored."""

    session: ReadingSessionId


@dataclass(frozen=True, slots=True)
class Postponed:
    """The worker gave no usable answer. The assessment stays pending."""

    session: ReadingSessionId
    code: Unusable
    # The attempts so far, this one included.
    attempts: int


@dataclass(frozen=True, slots=True)
class GivenUp:
    """The last attempt failed. The reading session gets no assessment."""

    session: ReadingSessionId
    code: Unusable
    attempts: int


type AssessmentOutcome = Assessed | Dropped | Stale | Postponed | GivenUp


@dataclass(frozen=True, slots=True)
class SentWord:
    """An unknown word of the reading session that the model is asked about."""

    word: UnknownWord
    # The text by which the model is asked.
    text: str
    near_match: str | None = None


@dataclass(frozen=True, slots=True)
class Material:
    parts: Sequence[Sequence[Page]]
    request: AssessmentRequest
    # The unknown words that the passage holds or that have a near match there.
    words: Sequence[SentWord] = ()
    # The other unknown words, which are explained in general.
    general: Sequence[UnknownWord] = ()
    # What the dictionary answered about both, once it was asked.
    looked_up: tuple[LookedUp, ...] | None = None


async def material(work: UnitOfWork, pending: PendingAssessment, today: date) -> Material | None:
    """What a reading session is assessed from, or None where no page of it has text."""
    session = await work.reading_sessions.read(pending.session)
    story = await passages.material(work, pending.session)
    if session is None or isinstance(session, Reading) or story is None:
        return None
    if not any(part.strip() for part in story.request.parts):
        return None
    account = await work.accounts.account(session.reader)
    if account is None:
        raise LookupError(f"reading session {session.id} names no stored account")
    summary = session.summary.text if isinstance(session, Completed) else None
    tier = tier_of(account, today)
    youngest, oldest = ages_of(tier)
    asked = questions_asked(session.goals)
    named = (await work.unknown_words.of_sessions([session.id])).get(session.id)
    words = sent_words(story.parts, named.words if named else ())
    sent = {each.word.id for each in words}
    general = [word for word in (named.words if named else ()) if word.id not in sent]
    asked_texts: dict[str, str] = {}
    for word in words:
        _ = asked_texts.setdefault(word_key(word.text), word.text)
    request = AssessmentRequest(
        story=story.request,
        summary=summary,
        # Where no device told a language, the one of the account, else of the book.
        own=pending.language or account.app_language or story.request.language,
        youngest=youngest,
        oldest=oldest,
        basic_questions=asked.basic,
        inferential_questions=asked.inferential,
        words=tuple(asked_texts.values()),
        general_words=tuple(word.text for word in general),
    )
    return Material(story.parts, request, words, general)


def sent_words(parts: Sequence[Sequence[Page]], named: Sequence[UnknownWord]) -> Sequence[SentWord]:
    """The words that the passage holds, and the typed ones that have a near match there."""
    text = [words_of(part) for part in parts]
    printed = [printed_words(part) for part in parts]
    found: list[SentWord] = []
    for word in named:
        if held_by(text, word.text):
            found.append(SentWord(word, word.text))
        # Other words come from the text itself: one that it lacks lost its photo.
        elif word.way == "typed" and (near := near_match(printed, word.text)) is not None:
            found.append(SentWord(word, near, near))
    return found


async def asked_before(
    work: UnitOfWork, session_id: ReadingSessionId, explanations: Sequence[Explanation]
) -> Sequence[Question]:
    """The stored questions of the words that this reading session asks again.

    Only a hand-in that told that the reader looked for words can show a word question.
    `explanations` are those of the assessment that is being stored: their near matches
    say which words were named today.
    """
    session = await work.reading_sessions.read(session_id)
    if session is None or isinstance(session, Reading):
        return ()
    if session_id not in await work.unknown_words.of_sessions([session_id]):
        return ()
    book = await work.books.get(session.book)
    if book is None:
        raise LookupError(f"reading session {session_id} names no stored book")
    near = {each.word: each.near_match for each in explanations if each.near_match is not None}
    words = [
        replace(word, text=near.get(word.id, word.text))
        for word in await work.unknown_words.of_reader(session.reader)
    ]
    wanted = to_ask_again(
        words,
        await work.unknown_words.askings(session.reader),
        book.language,
        session_id,
        day_of(session.day, session.started_at),
    )
    stored = await work.unknown_words.questions_of(wanted)
    return [stored[word] for word in wanted if word in stored]


def looked_up(finding: Finding, words: Sequence[Words]) -> Finding:
    """The finding with where its quote starts in the passage, if it is there."""
    quoted, page = quote_start(finding.passage_quote, words)
    return replace(finding, quoted=quoted, page=page)


async def look_up(
    database: Database,
    dictionary: Dictionary,
    clock: Clock,
    language: Language,
    words: Sequence[str],
) -> tuple[LookedUp, ...] | None:
    """What the dictionary says of each word with an answer, or None where no lookup was made.

    No lookup is made where the dictionary lacks the language or no word may be sent to it.
    No unit of work is open while the dictionary is asked. During an outage the stored
    answers still count. An answer is stored for every reader and names none, so a word
    is looked up once while it lasts.
    """
    if language not in dictionary.languages:
        return None
    terms = {word: term for word in words if (term := looked_up_as(word)) is not None}
    if not terms:
        return None
    wanted = list(dict.fromkeys(terms.values()))
    async with database.begin() as work:
        since = clock.now() - ANSWER_KEPT
        answers = dict(await work.dictionary_entries.of(dictionary.name, language, wanted, since))
    unanswered = [term for term in wanted if term not in answers]
    if unanswered:
        found = await dictionary.look_up(language, unanswered)
        if not isinstance(found, Rejected):
            new = {term: found.get(term) for term in unanswered}
            async with database.begin() as work:
                await work.dictionary_entries.store(dictionary.name, language, new, clock.now())
            answers |= new
    return tuple(LookedUp(word, answers[term]) for word, term in terms.items() if term in answers)


@dataclass(frozen=True, slots=True)
class AssessmentUseCases:
    database: Database
    assessor: Assessor
    identifiers: Identifiers
    clock: Clock
    # Where the instance has a retention period: asked in place of the assessor, and their
    # raw answers are kept.
    raw_models: RawAnswerModels | None = None
    # None: the instance has no dictionary.
    dictionary: Dictionary | None = None

    async def assess_next(self) -> AssessmentOutcome | None:
        """Handle one pending assessment that is due. Return None when none is.

        The attempt is stored before the worker is asked, and no unit of work
        is open during the question. An attempt that ends in a fault, or with
        the process, is thus tried again after its wait.
        """
        pending = await self.take()
        if pending is None:
            return None
        if pending.attempts >= MOST_ATTEMPTS:
            # The last attempt ended with a fault or with the process.
            return await self.give_up(pending, "assessor_unavailable", pending.attempts)
        found = await self.gather(pending)
        if found is None:
            return Dropped(pending.session)
        found = await self.informed(found)
        answer = await self.asked(pending, found)
        assessment = self.judged(pending.session, found, answer)
        if isinstance(assessment, Rejected):
            return await self.failed(pending, assessment.code)
        return await self.record(pending, found, assessment)

    async def take(self) -> PendingAssessment | None:
        """Count an attempt for one assessment that is due and make it due after its wait."""
        async with self.database.begin() as work:
            now = self.clock.now()
            pending = await work.assessments.claim(now)
            if pending is not None:
                until = now + retry_delay(pending.attempts, FIRST_RETRY_DELAY)
                await work.assessments.postpone(pending, until)
            return pending

    async def gather(self, pending: PendingAssessment) -> Material | None:
        async with self.database.begin() as work:
            # The hold makes this and the storing of a photo take turns.
            _ = await work.reading_sessions.get(pending.session)
            found = await material(work, pending, self.clock.now().date())
            if found is None:
                await work.assessments.remove(pending.session)
            return found

    async def informed(self, found: Material) -> Material:
        """The material with what the dictionary says of the words that are asked about."""
        if self.dictionary is None:
            return found
        words = [*found.request.words, *found.request.general_words]
        language = found.request.story.language
        answers = await look_up(self.database, self.dictionary, self.clock, language, words)
        entries = tuple(
            (each.word, each.entry.text) for each in answers or () if each.entry is not None
        )
        return replace(found, request=replace(found.request, dictionary=entries), looked_up=answers)

    async def asked(
        self, pending: PendingAssessment, found: Material
    ) -> Judgement | Rejected[AssessorRejection]:
        """The answer of the assessment worker. Its raw answers are kept, where there are any."""
        if self.raw_models is None:
            return await self.assessor.assess(found.request)
        told = await self.raw_models.assess(found.request)
        if told.raw_answers:
            await self.keep_answers(pending, found, told.raw_answers)
        return told.answer

    async def keep_answers(
        self, pending: PendingAssessment, found: Material, answers: Sequence[RawAnswer]
    ) -> None:
        asked = found.request
        async with self.database.begin() as work:
            # The hold makes this and the removal of a photo take turns.
            _ = await work.reading_sessions.get(pending.session)
            current = await material(work, pending, self.clock.now().date())
            # An answer about other pages can quote a photo that was removed since.
            if current is None or current.request.story.parts != asked.story.parts:
                return
            now = self.clock.now()
            told = ToldToModel(asked.own, asked.youngest, asked.oldest, found.looked_up)
            await work.kept.add_answers(
                [
                    KeptAnswer(
                        self.identifiers.new(), pending.session, None, "assessment", raw, now, told
                    )
                    for raw in answers
                ]
            )

    def judged(
        self,
        session: ReadingSessionId,
        found: Material,
        answer: Judgement | Rejected[AssessorRejection],
    ) -> Assessment | Rejected[Unusable]:
        """The assessment of an answer, with only the questions that can be asked.

        Each finding is marked with whether its quote is in the passage.
        """
        if isinstance(answer, Rejected):
            return answer
        origin = parse_origin(answer.model, answer.rubric)
        if isinstance(origin, Rejected):
            return origin
        words = [words_of(part) for part in found.parts]
        drafted = (
            quoted_question(
                QuestionId(self.identifiers.new()), draft, quote_start(draft.quote, words)
            )
            for draft in answer.questions
        )
        usable = [question for question in drafted if question is not None]
        asked = found.request
        basic = [each for each in usable if each.kind == "basic"][: asked.basic_questions]
        inferential = [each for each in usable if each.kind == "inferential"]
        inferential = inferential[: asked.inferential_questions]
        least = min(LEAST_INFERENTIAL_QUESTIONS, asked.inferential_questions)
        if len(basic) < asked.basic_questions or len(inferential) < least:
            return Rejected("assessment_unusable")
        # Without a summary nothing can be wrong in it or left out.
        findings = answer.findings if asked.summary is not None else ()
        explained = [
            *self.explained(found.words, answer.words, words),
            *self.explained_in_general(found.general, answer.general_words),
        ]
        return Assessment(
            id=AssessmentId(self.identifiers.new()),
            session=session,
            findings=tuple(looked_up(finding, words) for finding in findings),
            questions=(
                *basic,
                *inferential,
                *(question for _, question in explained if question is not None),
            ),
            origin=origin,
            assessed_at=self.clock.now(),
            explanations=tuple(explanation for explanation, _ in explained),
        )

    def explained(
        self,
        asked: Sequence[SentWord],
        written: Sequence[WordDraft],
        passage: Sequence[Words],
    ) -> Sequence[tuple[Explanation, Question | None]]:
        """The explanation of each sent word that has a usable entry, and its question.

        A word without one makes no answer unusable: no other question depends on it. One
        text that two words were sent by is asked once, about the first of them.
        """
        drafts: Mapping[str, WordDraft] = {
            word_key(draft.word): draft for draft in reversed(written)
        }
        found: list[tuple[Explanation, Question | None]] = []
        questioned: set[str] = set()
        for sent in asked:
            key = word_key(sent.text)
            draft = drafts.get(key)
            if draft is None or not draft.explanation.strip():
                continue
            quote = draft.question.quote
            question = quoted_question(
                QuestionId(self.identifiers.new()),
                replace(draft.question, kind="word", word=sent.word.id),
                quote_start(quote, passage),
            )
            if question is None or not quote_holds(quote, sent.text):
                continue
            explanation = Explanation(
                sent.word.id,
                draft.explanation.strip(),
                question.quote,
                question.page,
                sent.near_match,
            )
            found.append((explanation, None if key in questioned else question))
            questioned.add(key)
        return found

    def explained_in_general(
        self, asked: Sequence[UnknownWord], written: Sequence[WordDraft]
    ) -> Sequence[tuple[Explanation, Question]]:
        """The general explanation of each word that has a usable entry, and its question."""
        drafts: Mapping[str, WordDraft] = {
            word_key(draft.word): draft for draft in reversed(written)
        }
        found: list[tuple[Explanation, Question]] = []
        for word in asked:
            draft = drafts.get(word_key(word.text))
            if draft is None or not draft.explanation.strip():
                continue
            question = general_question(
                QuestionId(self.identifiers.new()),
                replace(draft.question, kind="word", word=word.id),
            )
            if question is not None:
                explanation = Explanation(word.id, draft.explanation.strip(), "", None)
                found.append((explanation, question))
        return found

    async def failed(self, pending: PendingAssessment, code: Unusable) -> Postponed | GivenUp:
        attempts = pending.attempts + 1
        if attempts >= MOST_ATTEMPTS:
            return await self.give_up(pending, code, attempts)
        return Postponed(pending.session, code, attempts)

    async def give_up(self, pending: PendingAssessment, code: Unusable, attempts: int) -> GivenUp:
        async with self.database.begin() as work:
            await work.assessments.remove(pending.session)
        return GivenUp(pending.session, code, attempts)

    async def record(
        self, pending: PendingAssessment, found: Material, assessment: Assessment
    ) -> Assessed | Stale:
        async with self.database.begin() as work:
            _ = await work.reading_sessions.get(pending.session)
            current = await material(work, pending, self.clock.now().date())
            if current is None or current.request.story.parts != found.request.story.parts:
                await work.assessments.retry_now(pending, self.clock.now())
                return Stale(pending.session)
            again = [
                asked_again(question, QuestionId(self.identifiers.new()))
                for question in await asked_before(work, pending.session, assessment.explanations)
            ]
            await work.assessments.record(
                replace(assessment, questions=(*assessment.questions, *again))
            )
        return Assessed(pending.session)
