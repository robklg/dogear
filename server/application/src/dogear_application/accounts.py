"""Creating accounts, signing in and signing out."""

import hashlib
from collections.abc import Sequence
from dataclasses import dataclass, replace
from datetime import UTC, date, datetime, timedelta
from typing import Literal

from dogear_application.ports import (
    Clock,
    Database,
    Identifiers,
    PasswordHasher,
    SignInToken,
    TokenDigest,
    Tokens,
    UnitOfWork,
)
from dogear_derived.tiers import tier_by_age, tier_of
from dogear_domain.accounts import (
    Account,
    AccountNameRejection,
    BirthDateRejection,
    ReaderRejection,
    Role,
    Tier,
    may_manage,
    may_set_tier,
    parse_account_name,
    parse_birth_date,
    takes_a_tier,
)
from dogear_domain.identifiers import AccountId
from dogear_domain.language import (
    BookLanguagesRejection,
    LanguageRejection,
    parse_book_languages,
    parse_language,
)
from dogear_domain.rejection import Rejected
from dogear_domain.skills import GoalsRejection, Skill, parse_goals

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


async def managed(
    work: UnitOfWork, principal: Account, account_id: AccountId
) -> Account | Rejected[ReaderRejection]:
    """The account that the principal changes a language of (ACC-006)."""
    # Before any lookup, so a reader learns nothing about which accounts exist.
    if principal.role != "parent" and principal.id != account_id:
        return Rejected("not_a_parent")
    account = await work.accounts.account(account_id)
    if account is None:
        return Rejected("account_not_found")
    if not may_manage(principal, account):
        return Rejected("account_not_a_reader")
    return account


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

    async def set_book_languages(
        self, principal: Account, account_id: AccountId, codes: Sequence[str]
    ) -> Account | Rejected[ReaderRejection | BookLanguagesRejection]:
        async with self.database.begin() as work:
            account = await managed(work, principal, account_id)
            if isinstance(account, Rejected):
                return account
            languages = parse_book_languages(codes)
            if isinstance(languages, Rejected):
                return languages
            await work.accounts.set_book_languages(account_id, languages)
        return replace(account, book_languages=languages)

    async def set_app_language(
        self, principal: Account, account_id: AccountId, code: str | None
    ) -> Account | Rejected[ReaderRejection | LanguageRejection]:
        """Replace the app language of an account. None clears it."""
        async with self.database.begin() as work:
            account = await managed(work, principal, account_id)
            if isinstance(account, Rejected):
                return account
            language = None
            if code is not None:
                language = parse_language(code)
                if isinstance(language, Rejected):
                    return language
            await work.accounts.set_app_language(account_id, language)
        return replace(account, app_language=language)

    async def set_goals(
        self, principal: Account, skills: Sequence[Skill]
    ) -> Account | Rejected[GoalsRejection]:
        """Replace the goals of the account that is signed in, and of no other."""
        goals = parse_goals(skills)
        if isinstance(goals, Rejected):
            return goals
        async with self.database.begin() as work:
            await work.accounts.set_goals(principal.id, goals)
        return replace(principal, goals=goals)

    async def set_tier(
        self,
        principal: Account,
        account_id: AccountId,
        birth_date: date | None,
        given_tier: Tier | None,
    ) -> Account | Rejected[ReaderRejection | BirthDateRejection]:
        """Replace the birth date and the given tier of a reader. None clears one."""
        if not may_set_tier(principal):
            return Rejected("not_a_parent")
        async with self.database.begin() as work:
            account = await work.accounts.account(account_id)
            if account is None:
                return Rejected("account_not_found")
            if not takes_a_tier(account):
                return Rejected("account_not_a_reader")
            born = None
            if birth_date is not None:
                born = parse_birth_date(birth_date, self._today())
                if isinstance(born, Rejected):
                    return born
            await work.accounts.set_tier(account_id, born, given_tier)
        return replace(account, birth_date=born, given_tier=given_tier)

    def tier_of(self, account: Account) -> Tier:
        return tier_of(account, self._today())

    def tier_by_age(self, account: Account) -> Tier | None:
        """The tier of the age alone, or None without a birth date."""
        if account.birth_date is None:
            return None
        return tier_by_age(account.birth_date, self._today())

    def _today(self) -> date:
        return self.clock.now().astimezone(UTC).date()

    async def household(
        self, principal: Account
    ) -> tuple[Account, ...] | Rejected[Literal["not_a_parent"]]:
        if principal.role != "parent":
            return Rejected("not_a_parent")
        async with self.database.begin() as work:
            return await work.accounts.household()
