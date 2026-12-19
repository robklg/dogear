"""Creating accounts, signing in and signing out."""

import hashlib
from dataclasses import dataclass
from datetime import datetime, timedelta
from typing import Literal

from dogear_application.ports import (
    Clock,
    Database,
    Identifiers,
    PasswordHasher,
    SignInToken,
    TokenDigest,
    Tokens,
)
from dogear_domain.accounts import Account, AccountNameRejection, Role, parse_account_name
from dogear_domain.identifiers import AccountId
from dogear_domain.rejection import Rejected

SIGN_IN_LIFETIME = timedelta(days=90)

type CreateRejection = AccountNameRejection | Literal["account_name_taken", "password_blank"]
type SignInRejection = Literal["credentials_rejected"]


@dataclass(frozen=True, slots=True)
class SignedIn:
    account: Account
    token: SignInToken
    expires_at: datetime


def digest_of(token: str) -> TokenDigest:
    """The core server stores the digest, so a copy of its data signs nobody in."""
    return TokenDigest(hashlib.sha256(token.encode()).digest())


@dataclass(frozen=True, slots=True)
class AccountUseCases:
    database: Database
    hasher: PasswordHasher
    tokens: Tokens
    identifiers: Identifiers
    clock: Clock

    async def create(
        self, name: str, role: Role, password: str
    ) -> Account | Rejected[CreateRejection]:
        parsed = parse_account_name(name)
        if isinstance(parsed, Rejected):
            return parsed
        if not password.strip():
            return Rejected("password_blank")
        account = Account(id=AccountId(self.identifiers.new()), name=parsed, role=role)
        password_hash = await self.hasher.hash(password)
        async with self.database.begin() as work:
            added = await work.accounts.add(account, password_hash)
        return account if added else Rejected("account_name_taken")

    async def sign_in(self, name: str, password: str) -> SignedIn | Rejected[SignInRejection]:
        parsed = parse_account_name(name)
        if isinstance(parsed, Rejected):
            return Rejected("credentials_rejected")
        async with self.database.begin() as work:
            credential = await work.accounts.credential_by_name(parsed)
        if credential is None or not await self.hasher.verify(password, credential.password_hash):
            return Rejected("credentials_rejected")
        token = self.tokens.new()
        expires_at = self.clock.now() + SIGN_IN_LIFETIME
        async with self.database.begin() as work:
            await work.accounts.record_sign_in(digest_of(token), credential.account.id, expires_at)
        return SignedIn(account=credential.account, token=token, expires_at=expires_at)

    async def signed_in_account(self, token: str) -> Account | None:
        async with self.database.begin() as work:
            return await work.accounts.account_by_sign_in(digest_of(token), self.clock.now())

    async def sign_out(self, token: str) -> None:
        async with self.database.begin() as work:
            await work.accounts.end_sign_in(digest_of(token))
