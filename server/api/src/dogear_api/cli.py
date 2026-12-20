"""Commands for the person who runs an instance: ``python -m dogear_api.cli``.

There is no public sign-up, so an account is created here.
"""

import argparse
import asyncio
import getpass
import sys

from dogear_api.composition import production
from dogear_domain.accounts import ROLES, Account, Role, role_named
from dogear_domain.rejection import Rejected


class Arguments(argparse.Namespace):
    name: str = ""
    role: str = ""


async def create_account(name: str, role: Role, password: str) -> Account | Rejected[str]:
    instance = production()
    try:
        return await instance.wiring.accounts.create(name, role, password)
    finally:
        await instance.close()


def main() -> int:
    parser = argparse.ArgumentParser(prog="dogear", description=__doc__)
    commands = parser.add_subparsers(required=True)
    command = commands.add_parser("create-account", help="create an account; asks for a password")
    _ = command.add_argument("name")
    _ = command.add_argument("role", choices=ROLES)
    arguments = parser.parse_args(namespace=Arguments())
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


if __name__ == "__main__":
    sys.exit(main())
