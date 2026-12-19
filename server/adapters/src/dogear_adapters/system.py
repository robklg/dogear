"""The clock, new identifiers and secrets of the machine the core server runs on."""

import secrets
from datetime import UTC, datetime
from typing import override
from uuid import UUID, uuid7

from dogear_application.ports import Clock, Identifiers, SignInToken, Tokens

TOKEN_BYTES = 32


class SystemClock(Clock):
    @override
    def now(self) -> datetime:
        return datetime.now(UTC)


class TimeOrderedIdentifiers(Identifiers):
    """UUID version 7: later identifiers sort after earlier ones, which keeps indexes compact."""

    @override
    def new(self) -> UUID:
        return uuid7()


class SecretTokens(Tokens):
    @override
    def new(self) -> SignInToken:
        return SignInToken(secrets.token_urlsafe(TOKEN_BYTES))
