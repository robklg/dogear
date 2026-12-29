"""`python -m evals`: see `CLAUDE.md`."""

import argparse
import asyncio
import os
import sys
import time
from collections.abc import Callable, Mapping, Sequence
from dataclasses import dataclass
from datetime import UTC, datetime
from pathlib import Path

import httpx

from dogear_adapters.wiktionary import WiktionaryDictionary, new_client
from dogear_domain.rejection import Rejected
from evals import story_cases
from evals.anthropic_model import AnthropicModel
from evals.basic_question_report import render_basic_questions
from evals.basic_questions import CHECK_FILE as BASIC_CHECK
from evals.basic_questions import PASSAGES, evaluate_basic_questions, load_check, load_passages
from evals.cases import JUDGE_PAIRS, TEXTS, load_judge_pairs, load_texts
from evals.dictionary import CASES_FILE as DICTIONARY_CASES
from evals.dictionary import PAIRS_FILE as DICTIONARY_PAIRS
from evals.dictionary import EntriesFile, evaluate_dictionary, lookup
from evals.dictionary import load_cases as load_dictionary_cases
from evals.dictionary import load_pairs as load_dictionary_pairs
from evals.dictionary_report import render_dictionary
from evals.memory import evaluate_memory
from evals.memory_report import names_of_letters, render_memory, side_by_side
from evals.models import Model
from evals.page_break_report import render_breaks
from evals.page_breaks import Book, book_cases, evaluate_breaks
from evals.page_pictures import Pictures, Sips
from evals.page_report import render_pages
from evals.pages import View, evaluate_pages, load_views
from evals.question_report import render_questions
from evals.question_wording import PAIRS_FILE as QUESTION_WORDING_PAIRS
from evals.question_wording import evaluate_question_wording
from evals.question_wording import load_cases as load_wording_cases
from evals.question_wording import load_pairs as load_wording_pairs
from evals.question_wording_report import render_question_wording
from evals.questions import JUDGE_PAIRS as QUESTION_PAIRS
from evals.questions import NOTES_DIR, evaluate_questions, load_cases, load_pairs
from evals.report import render
from evals.retelling_report import render_retellings
from evals.retellings import PAIRS_FILE as RETELLING_PAIRS
from evals.retellings import RETELLING_PASSAGES, evaluate_retellings
from evals.retellings import load_cases as load_retelling_cases
from evals.retellings import load_pairs as load_retelling_pairs
from evals.run import evaluate
from evals.second_look_report import render_second_looks
from evals.second_looks import Target, evaluate_second_looks, load_targets
from evals.session import Session
from evals.story_note_report import render_story_notes
from evals.story_notes_set import evaluate_story_notes
from evals.underline_report import render_underlines
from evals.underlines import Photo, PhotosError, evaluate_underlines, load_photos
from evals.word_report import render_words
from evals.words import CASES_FILE as WORD_CASES
from evals.words import PAIRS_FILE as WORD_PAIRS
from evals.words import evaluate_words
from evals.words import load_cases as load_word_cases
from evals.words import load_pairs as load_word_pairs

KEY = "ANTHROPIC_API_KEY"
BOUND = 15.0
USAGE_FAULT = 2
# A service gave no answer.
NO_SERVICE = 1
CONTACT = "DOGEAR_DICTIONARY_CONTACT"
SETS = (
    "check",
    "memory",
    "breaks",
    "questions",
    "basic-questions",
    "words",
    "underlines",
    "pages",
    "dictionary-lookup",
    "dictionary",
    "story-notes",
    "retellings",
    "second-look",
    "question-wording",
)
# The sets that read photos of real pages, which leave no trace (EVAL-004).
PHOTO_SETS = ("underlines", "pages", "second-look")


class Arguments(argparse.Namespace):
    set: str = "check"
    run: str = ""
    texts: str = ""
    photos: str = ""
    budget: float = BOUND


@dataclass(frozen=True)
class Places:
    """Where a run reads its texts and writes its answers, and how it reaches the dictionary."""

    runs: Path = Path(".work/evals")
    texts: Path = TEXTS
    pairs: Path = JUDGE_PAIRS
    stories: Path = story_cases.STORIES
    story_pairs: Path = story_cases.JUDGE_PAIRS
    question_notes: Path = NOTES_DIR
    question_pairs: Path = QUESTION_PAIRS
    passages: Path = PASSAGES
    basic_question_check: Path = BASIC_CHECK
    word_cases: Path = WORD_CASES
    word_pairs: Path = WORD_PAIRS
    dictionary_cases: Path = DICTIONARY_CASES
    dictionary_pairs: Path = DICTIONARY_PAIRS
    retelling_passages: Path = RETELLING_PASSAGES
    retelling_pairs: Path = RETELLING_PAIRS
    question_wording_pairs: Path = QUESTION_WORDING_PAIRS
    # Outside git: the text of a dictionary is under CC BY-SA.
    dictionary_entries: Path = Path(".work/evals/dictionary-entries.json")
    # None: the dictionary is reached over HTTP.
    dictionary_transport: httpx.AsyncBaseTransport | None = None


async def looked_up(places: Places, contact: str | None) -> int:
    """Look up the words of the cases, and write what the dictionary said of them."""
    cases = load_dictionary_cases(places.dictionary_cases)
    async with new_client(contact, places.dictionary_transport) as client:
        said = await lookup(cases, WiktionaryDictionary(client), datetime.now(UTC))
    if isinstance(said, Rejected):
        _ = sys.stderr.write(f"{said.code}: no answer of the dictionary, so no file is written.\n")
        return NO_SERVICE
    places.dictionary_entries.parent.mkdir(parents=True, exist_ok=True)
    _ = places.dictionary_entries.write_text(said.model_dump_json(indent=2), encoding="utf-8")
    without = [one for one in said.words if one.text is None]
    held = len(said.words) - len(without)
    lines = [f"{held} of {len(said.words)} words have an entry. Without one:"]
    lines += [f"{one.language}: {one.word}" for one in without] or ["None."]
    _ = sys.stdout.write("\n".join(lines) + "\n")
    return 0


def read_entries(places: Places) -> EntriesFile | None:
    path = places.dictionary_entries
    if not path.exists():
        return None
    return EntriesFile.model_validate_json(path.read_text(encoding="utf-8"))


def run_dictionary(
    session: Callable[[], Session],
    names: tuple[str, ...],
    places: Places,
    held: EntriesFile | None,
) -> str:
    cases = load_dictionary_cases(places.dictionary_cases, names)
    pairs = load_dictionary_pairs(places.word_pairs, places.dictionary_pairs)
    entries = None if held is None else held.entries()
    return render_dictionary(asyncio.run(evaluate_dictionary(session(), cases, entries, pairs)))


def run_check(session: Callable[[], Session], names: tuple[str, ...], places: Places) -> str:
    texts, pairs = load_texts(places.texts, names), load_judge_pairs(places.pairs)
    return render(asyncio.run(evaluate(session(), texts, pairs)))


def run_memory(
    session: Callable[[], Session], names: tuple[str, ...], places: Places, directory: Path
) -> str:
    stories = story_cases.load_stories(places.stories, names)
    pairs = load_judge_pairs(places.story_pairs)
    results = asyncio.run(evaluate_memory(session(), stories, pairs))
    for story in stories:
        page = side_by_side(results, story)
        _ = (directory / f"{story.name}.md").write_text(page, encoding="utf-8")
    letters = names_of_letters(results, stories)
    _ = (directory / "letters.md").write_text(letters, encoding="utf-8")
    return render_memory(results)


def run_story_notes(session: Callable[[], Session], names: tuple[str, ...], places: Places) -> str:
    stories = story_cases.load_stories(places.stories, names)
    pairs = load_judge_pairs(places.story_pairs)
    results = asyncio.run(evaluate_story_notes(session(), stories, pairs))
    return render_story_notes(results, stories)


def run_retellings(session: Callable[[], Session], names: tuple[str, ...], places: Places) -> str:
    cases = load_retelling_cases(places.passages, places.retelling_passages, names)
    pairs = load_retelling_pairs(places.retelling_pairs)
    return render_retellings(asyncio.run(evaluate_retellings(session(), cases, pairs)))


def run_breaks(session: Callable[[], Session], names: tuple[str, ...], places: Places) -> str:
    stories = story_cases.load_stories(places.stories, names)
    # The reading sessions of a story follow each other, so they are one text.
    books = [Book(held.name, held.language, "\n\n".join(held.sessions)) for held in stories]
    cases = [case for book in books for case in book_cases(book)]
    return render_breaks(asyncio.run(evaluate_breaks(session(), cases)))


def run_questions(session: Callable[[], Session], names: tuple[str, ...], places: Places) -> str:
    cases = load_cases(places.texts, places.stories, places.question_notes, names)
    pairs = load_pairs(places.question_pairs)
    return render_questions(asyncio.run(evaluate_questions(session(), cases, pairs)))


def run_basic_questions(
    session: Callable[[], Session], names: tuple[str, ...], places: Places
) -> str:
    cases = load_passages(places.passages, names)
    check = load_check(places.basic_question_check)
    return render_basic_questions(asyncio.run(evaluate_basic_questions(session(), cases, check)))


def run_question_wording(
    session: Callable[[], Session], names: tuple[str, ...], places: Places
) -> str:
    cases = load_wording_cases(places.passages, places.stories, places.texts, names)
    pairs = load_wording_pairs(places.question_wording_pairs)
    return render_question_wording(asyncio.run(evaluate_question_wording(session(), cases, pairs)))


def run_words(session: Callable[[], Session], names: tuple[str, ...], places: Places) -> str:
    cases = load_word_cases(places.word_cases, names)
    pairs = load_word_pairs(places.word_pairs)
    return render_words(asyncio.run(evaluate_words(session(), cases, pairs)))


def run_underlines(session: Callable[[], Session], photos: tuple[Photo, ...]) -> str:
    return render_underlines(asyncio.run(evaluate_underlines(session(), photos)))


def run_pages(session: Callable[[], Session], views: tuple[View, ...]) -> str:
    return render_pages(asyncio.run(evaluate_pages(session(), views)))


def run_second_looks(session: Callable[[], Session], targets: tuple[Target, ...]) -> str:
    return render_second_looks(asyncio.run(evaluate_second_looks(session(), targets)))


def photos_run(name: str, named: str, pictures: Pictures) -> Callable[[Callable[[], Session]], str]:
    """The run of a set on photos, with everything read and made that it sends."""
    if name == "pages":
        views = asyncio.run(load_views(named, pictures))
        return lambda session: run_pages(session, views)
    if name == "second-look":
        targets = asyncio.run(load_targets(named, pictures))
        return lambda session: run_second_looks(session, targets)
    photos = load_photos(named)
    return lambda session: run_underlines(session, photos)


type Run = Callable[[Callable[[], Session]], str]


class RefusedError(Exception):
    """What a run reads first is at fault, so it does not start."""


def dictionary_run(names: tuple[str, ...], places: Places) -> Run:
    held = read_entries(places)
    if held is not None and not held.is_of(load_dictionary_cases(places.dictionary_cases)):
        raise RefusedError(
            "The file of entries was looked up for other words: run SET=dictionary-lookup again."
        )
    return lambda session: run_dictionary(session, names, places, held)


def run_of(arguments: Arguments, places: Places, pictures: Pictures | None, directory: Path) -> Run:
    """The run of the chosen set, with a check of what has to hold before anything is made."""
    names = tuple(name for name in arguments.texts.split(",") if name)
    if arguments.set in PHOTO_SETS:
        try:
            return photos_run(arguments.set, arguments.photos, pictures or Sips())
        except PhotosError as fault:
            raise RefusedError(str(fault)) from fault
    if arguments.set == "dictionary":
        return dictionary_run(names, places)
    if arguments.set == "memory":
        return lambda session: run_memory(session, names, places, directory)
    of_texts = {
        "breaks": run_breaks,
        "questions": run_questions,
        "basic-questions": run_basic_questions,
        "words": run_words,
        "story-notes": run_story_notes,
        "retellings": run_retellings,
        "question-wording": run_question_wording,
    }
    run = of_texts.get(arguments.set, run_check)
    return lambda session: run(session, names, places)


def main(
    argv: Sequence[str],
    environ: Mapping[str, str],
    make_model: Callable[[str], Model] = AnthropicModel,
    places: Places | None = None,
    pictures: Pictures | None = None,
) -> int:
    places = places or Places()
    parser = argparse.ArgumentParser(prog="python -m evals")
    _ = parser.add_argument("--set", choices=SETS, default="check", help="what is evaluated")
    _ = parser.add_argument("--run", default="", help="the name of a run to start or continue")
    _ = parser.add_argument("--texts", default="", help="texts or stories, with commas; else all")
    _ = parser.add_argument("--photos", default="", help="the directory of the photos and key")
    _ = parser.add_argument("--budget", type=float, default=BOUND, help="the bound in dollars")
    arguments = parser.parse_args(argv, namespace=Arguments())
    # It asks no model, so it needs no key.
    if arguments.set == "dictionary-lookup":
        contact = environ.get(CONTACT) or None
        return asyncio.run(looked_up(places, contact))
    key = environ.get(KEY)
    if not key:
        _ = sys.stderr.write(f"{KEY} is not set, so no run starts.\n")
        return USAGE_FAULT
    directory = places.runs / (arguments.run or time.strftime("%Y%m%d-%H%M%S"))

    # Read before anything is made, so that a fault of them leaves nothing behind.
    try:
        run = run_of(arguments, places, pictures, directory)
    except RefusedError as fault:
        _ = sys.stderr.write(f"{fault} No run starts.\n")
        return USAGE_FAULT

    def session() -> Session:
        held = Session(make_model(key), directory, arguments.budget)
        # A run on photos prints no path (EVAL-004).
        where = "" if arguments.set in PHOTO_SETS else f": answers in {directory}"
        _ = sys.stdout.write(f"Run {directory.name}{where}\n")
        _ = sys.stdout.flush()
        return held

    report = run(session)
    _ = (directory / "report.md").write_text(report, encoding="utf-8")
    _ = sys.stdout.write(report)
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:], os.environ))
