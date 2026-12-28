"""The archive of what was kept, as a tar stream: each photo, each raw answer, and what is stored.

One folder for each reading session. A name of a file holds no title and no name of a person, and
the `.gitignore` of the archive keeps it out of git wherever it is unpacked.
"""

import io
import json
import sys
import tarfile
from dataclasses import asdict
from datetime import date, datetime
from typing import IO
from uuid import UUID

from dogear_application.kept import Evidence, KeptUseCases, Wanted
from dogear_application.ports import KeptAnswer, ListedPhoto, LookedUp
from dogear_derived.words import day_of
from dogear_domain.photo import PhotoMediaType

# Where the archive goes: standard output, or a stream in memory.
type Stream = IO[bytes] | io.BytesIO
FOLDER = "kept"
# The files hold what a photo shows, so only their owner reads them.
MODE = 0o600
SUFFIXES: dict[PhotoMediaType, str] = {
    "image/jpeg": "jpg",
    "image/png": "png",
    "image/webp": "webp",
}


def plain(value: object) -> str:
    """What JSON has no form of: a moment, a day and an identifier."""
    match value:
        case datetime() | date():
            return value.isoformat()
        case UUID():
            return str(value)
        case _:
            raise TypeError(f"no JSON form for a {type(value).__name__}")


def add(
    archive: tarfile.TarFile, name: str, content: bytes, moment: datetime | None = None
) -> None:
    member = tarfile.TarInfo(name)
    member.size = len(content)
    member.mode = MODE
    member.mtime = 0 if moment is None else int(moment.timestamp())
    archive.addfile(member, io.BytesIO(content))


def add_json(archive: tarfile.TarFile, name: str, value: object) -> None:
    text = json.dumps(value, default=plain, ensure_ascii=False, indent=2)
    add(archive, name, f"{text}\n".encode())


def folder_of(evidence: Evidence, taken: set[str]) -> str:
    """The day and the start of the identifier; the whole one where two folders would be one."""
    session = evidence.session
    day = day_of(session.day, session.started_at).isoformat()
    name = f"{FOLDER}/{day}-{str(session.id)[:8]}"
    if name in taken:
        name = f"{FOLDER}/{day}-{session.id}"
    taken.add(name)
    return name


def stored(evidence: Evidence) -> dict[str, object]:
    """What the core server stores of the reading session. No birth date and no tier."""
    book = evidence.book
    words = () if evidence.words is None else evidence.words.words
    return {
        "reader": evidence.reader,
        "book": {
            "title": book.title,
            "author": book.author,
            "language": book.language,
            "page_count": book.page_count,
        },
        "state": type(evidence.session).__name__,
        "session": asdict(evidence.session),
        "scans": [asdict(scan) for scan in evidence.scans],
        "photo_pages": [asdict(each) for each in evidence.photo_pages],
        "photos_not_used": evidence.photos_not_used,
        "page_breaks": [asdict(each) for each in evidence.page_breaks],
        "unknown_words": [
            {
                **asdict(word),
                "explanation": asdict(evidence.explanations[word.id])
                if word.id in evidence.explanations
                else None,
            }
            for word in words
        ],
        "assessment": None if evidence.assessment is None else asdict(evidence.assessment),
        "answers": [asdict(each) for each in evidence.answers],
        "story_notes": None if evidence.story_notes is None else asdict(evidence.story_notes),
    }


def about(answer: KeptAnswer) -> dict[str, object]:
    """What is known of a raw answer beside its text."""
    told = answer.told
    return {
        "kind": answer.kind,
        "stop_reason": answer.raw.stop_reason,
        "model_id": answer.raw.model,
        "instructions_version": answer.raw.instructions,
        "kept_at": answer.kept_at,
        **(
            {}
            if told is None
            else {"own_language": told.own, "youngest": told.youngest, "oldest": told.oldest}
        ),
        **(
            {}
            if told is None or told.dictionary is None
            else {"dictionary": [said(each) for each in told.dictionary]}
        ),
    }


def said(looked_up: LookedUp) -> dict[str, object]:
    """What the dictionary said of one word, or that it does not hold it."""
    entry = looked_up.entry
    if entry is None:
        return {"word": looked_up.word, "held": False}
    return {"word": looked_up.word, "held": True, **asdict(entry)}


async def add_photo(
    archive: tarfile.TarFile,
    kept: KeptUseCases,
    stem: str,
    listed: ListedPhoto,
    evidence: Evidence,
) -> None:
    scan = next((each for each in evidence.scans if each.id == listed.scan), None)
    answers = [each for each in evidence.kept.answers if each.scan == listed.scan]
    photo = await kept.photo(listed.scan)
    # Removed since the reading session was found.
    if photo is None:
        return
    suffix = SUFFIXES[photo.photo.media_type]
    add(archive, f"{stem}.{suffix}", photo.photo.content, photo.kept_at)
    listing: list[dict[str, object]] = []
    numbers: dict[str, int] = {}
    for answer in answers:
        numbers[answer.kind] = numbers.get(answer.kind, 0) + 1
        name = f"{stem}.{answer.kind}-{numbers[answer.kind]}.txt"
        add(archive, name, answer.raw.text.encode(), answer.kept_at)
        listing.append({"file": name.rpartition("/")[2], **about(answer)})
    add_json(
        archive,
        f"{stem}.json",
        {
            "scan": listed.scan,
            "media_type": listed.media_type,
            "kept_at": listed.kept_at,
            "read": None if scan is None else asdict(scan),
            "raw_answers": listing,
        },
    )


async def add_session(
    archive: tarfile.TarFile,
    kept: KeptUseCases,
    folder: str,
    evidence: Evidence,
    wanted: Wanted,
) -> None:
    add_json(archive, f"{folder}/reading-session.json", stored(evidence))
    earlier = [[asdict(note) for note in notes] for notes in evidence.earlier_notes]
    add_json(archive, f"{folder}/earlier-story-notes.json", earlier)
    for number, listed in enumerate(evidence.kept.photos, start=1):
        if wanted.photo is not None and listed.scan != wanted.photo:
            continue
        await add_photo(archive, kept, f"{folder}/{number:02}-{listed.scan}", listed, evidence)
    assessed = (each for each in evidence.kept.answers if each.kind == "assessment")
    for number, answer in enumerate(assessed, start=1):
        stem = f"{folder}/assessment-{number}"
        add(archive, f"{stem}.txt", answer.raw.text.encode(), answer.kept_at)
        add_json(archive, f"{stem}.json", about(answer))


async def write_archive(kept: KeptUseCases, wanted: Wanted, stream: Stream) -> int:
    """Write what was kept of each reading session that matches, and give the exit status.

    One photo is in memory at a time. What was found goes to standard error, as numbers and names
    of folders, because the stream holds the archive.
    """
    found = await kept.find(wanted)
    taken: set[str] = set()
    with tarfile.open(fileobj=stream, mode="w|") as archive:
        if found:
            add(archive, f"{FOLDER}/.gitignore", b"*\n")
        for evidence in found:
            folder = folder_of(evidence, taken)
            await add_session(archive, kept, folder, evidence, wanted)
            _ = sys.stderr.write(f"{folder}\n")
    if not found:
        _ = sys.stderr.write("nothing is kept that matches\n")
        return 1
    _ = sys.stderr.write(f"reading sessions: {len(found)}\n")
    return 0
