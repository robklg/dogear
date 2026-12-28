"""Commands for the person who runs an instance: ``python -m dogear_api.cli``.

There is no public sign-up, so an account is created here. What was kept of a reading session, to
look into a complaint, comes out here too.
"""

import argparse
import asyncio
import getpass
import sys
from collections.abc import Sequence
from datetime import date
from uuid import UUID

from dogear_api.composition import production
from dogear_api.kept_archive import Stream, write_archive
from dogear_application.kept import Wanted
from dogear_domain.accounts import ROLES, Account, Role, role_named
from dogear_domain.identifiers import ReadingSessionId, ScanId
from dogear_domain.rejection import Rejected

EXPORT_KEPT = "export-kept"
USE_OF_EXPORT = f"python -m dogear_api.cli {EXPORT_KEPT} [choices] | tar -x"


class Arguments(argparse.Namespace):
    command: str = ""
    name: str = ""
    role: str = ""
    reader: str | None = None
    book: str | None = None
    day: date | None = None
    page: int | None = None
    word: str | None = None
    session: ReadingSessionId | None = None
    photo: ScanId | None = None


def day(given: str) -> date:
    return date.fromisoformat(given)


def reading_session(given: str) -> ReadingSessionId:
    return ReadingSessionId(UUID(given))


def photo(given: str) -> ScanId:
    return ScanId(UUID(given))


async def create_account(name: str, role: Role, password: str) -> Account | Rejected[str]:
    instance = production()
    try:
        return await instance.wiring.accounts.create(name, role, password)
    finally:
        await instance.close()


async def export_kept(wanted: Wanted, stream: Stream) -> int:
    instance = production()
    try:
        return await write_archive(instance.wiring.kept, wanted, stream)
    finally:
        await instance.close()


def parser_of_commands() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(prog="dogear", description=__doc__)
    commands = parser.add_subparsers(required=True, dest="command")
    command = commands.add_parser("create-account", help="create an account; asks for a password")
    _ = command.add_argument("name")
    _ = command.add_argument("role", choices=ROLES)
    export = commands.add_parser(
        EXPORT_KEPT,
        help="write what was kept of photos of pages as a tar archive to standard output",
        description=(
            "What was kept of each reading session that matches all that is given, "
            "and without a choice all that is kept."
        ),
    )
    _ = export.add_argument("--reader", help="the name of the reader")
    _ = export.add_argument("--book", help="a part of the title of the book")
    _ = export.add_argument("--day", type=day, help="a day of reading, as 2026-03-14")
    _ = export.add_argument(
        "--page", type=int, help="a page number, as read on a photo or as the app tells it"
    )
    _ = export.add_argument("--word", help="an unknown word or an underlined one")
    _ = export.add_argument("--session", type=reading_session, help="a reading session")
    _ = export.add_argument("--photo", type=photo, help="one photo")
    return parser


def account_created(parser: argparse.ArgumentParser, arguments: Arguments) -> int:
    role = role_named(arguments.role)
    if role is None:
        parser.error(f"unknown role: {arguments.role}")
    # A terminal is asked without echo. A script supplies the password on standard input.
    password = getpass.getpass() if sys.stdin.isatty() else sys.stdin.readline().rstrip("\n")
    created = asyncio.run(create_account(arguments.name, role, password))
    if isinstance(created, Rejected):
        _ = sys.stderr.write(f"refused: {created.code}\n")
        return 1
    _ = sys.stdout.write(f"created the {created.role} account {created.name}\n")
    return 0


def main(given: Sequence[str] | None = None) -> int:
    parser = parser_of_commands()
    arguments = parser.parse_args(given, namespace=Arguments())
    if arguments.command != EXPORT_KEPT:
        return account_created(parser, arguments)
    if sys.stdout.isatty():
        parser.error(f"the archive is not for a terminal: {USE_OF_EXPORT}")
    wanted = Wanted(
        reader=arguments.reader,
        book=arguments.book,
        day=arguments.day,
        page=arguments.page,
        word=arguments.word,
        session=arguments.session,
        photo=arguments.photo,
    )
    return asyncio.run(export_kept(wanted, sys.stdout.buffer))


if __name__ == "__main__":
    sys.exit(main())
