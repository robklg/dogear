"""Signing in and out, and the account that is signed in."""

from dataclasses import dataclass
from typing import override
from uuid import UUID

from fastapi.responses import Response

from dogear_api import models
from dogear_api.server import HTTPResult
from dogear_api.server.services import AccountsService
from dogear_api.services.problems import refused
from dogear_application.accounts import SIGN_IN_LIFETIME, AccountUseCases
from dogear_application.rewards import OfferedTheme, ThemesView, ThemeUseCases
from dogear_domain.accounts import Account
from dogear_domain.identifiers import AccountId
from dogear_domain.rejection import Rejected

COOKIE_NAME = "dogear_sign_in"


def account_model(account: Account, viewer: Account, use_cases: AccountUseCases) -> models.Account:
    """The account as ``viewer`` may see it: a birth date and a given tier only for a parent."""
    model = models.Account(
        id=account.id,
        name=account.name,
        role=account.role,
        bookLanguages=list(account.book_languages),
        tier=models.Tier(use_cases.tier_of(account)),
        goals=list(account.goals),
    )
    if account.app_language is not None:
        model.appLanguage = account.app_language
    if account.theme is not None:
        model.theme = account.theme
    if viewer.role == "parent" and account.birth_date is not None:
        model.birthDate = account.birth_date
        by_age = use_cases.tier_by_age(account)
        if by_age is not None:
            model.tierByAge = models.Tier(by_age)
    if viewer.role == "parent" and account.given_tier is not None:
        model.givenTier = models.Tier(account.given_tier)
    return model


def theme_model(offered: OfferedTheme) -> models.OfferedTheme:
    model = models.OfferedTheme(theme=offered.theme, owned=offered.owned)
    if offered.price is not None:
        model.price = offered.price
    condition = offered.condition
    if condition is not None:
        model.condition = models.ThemeCondition(
            kind=condition.kind, target=condition.target, reached=condition.reached
        )
    return model


def themes_model(view: ThemesView) -> models.ThemeList:
    return models.ThemeList(points=view.points, themes=[theme_model(each) for each in view.themes])


def sets_null(body: models.AppLanguage | models.ThemeChoice | models.TierSettings) -> bool:
    """A value is cleared by leaving it out: the contract knows no null."""
    return any(getattr(body, name) is None for name in body.model_fields_set)


@dataclass(frozen=True, slots=True)
class SignInCookie:
    """Scripts cannot read the cookie, and no other site can send it.

    ``secure`` is off only for a local instance that is served without TLS.
    """

    secure: bool = True

    def header(self, token: str, max_age: int) -> str:
        attributes = [f"{COOKIE_NAME}={token}", f"Max-Age={max_age}", "Path=/api", "HttpOnly"]
        attributes.append("SameSite=Strict")
        if self.secure:
            attributes.append("Secure")
        return "; ".join(attributes)


@dataclass(frozen=True, slots=True)
class Accounts(AccountsService[Account]):
    use_cases: AccountUseCases
    themes: ThemeUseCases
    cookie: SignInCookie
    # For how many days the instance keeps photos of pages, or None where it keeps none.
    photos_kept_days: int | None = None

    def model(self, account: Account, viewer: Account) -> models.Account:
        """The account as ``viewer`` may see it, with what the instance tells every account."""
        model = account_model(account, viewer, self.use_cases)
        if self.photos_kept_days is not None:
            model.photosKeptDays = self.photos_kept_days
        return model

    @override
    async def sign_in(
        self, *, body: models.Credentials
    ) -> models.Account | HTTPResult[models.Account | models.Problem] | Response:
        signed_in = await self.use_cases.sign_in(body.name, body.password.get_secret_value())
        if isinstance(signed_in, Rejected):
            return refused(signed_in.code)
        lifetime = int(SIGN_IN_LIFETIME.total_seconds())
        return HTTPResult(
            200,
            self.model(signed_in.account, signed_in.account),
            headers={"set-cookie": self.cookie.header(signed_in.token, lifetime)},
        )

    @override
    async def sign_out(
        self, *, dogear_sign_in: str | None
    ) -> HTTPResult[models.Fault] | Response | None:
        if dogear_sign_in is not None:
            await self.use_cases.sign_out(dogear_sign_in)
        return HTTPResult(204, headers={"set-cookie": self.cookie.header("", max_age=0)})

    @override
    async def get_account(
        self, *, principal: Account
    ) -> models.Account | HTTPResult[models.Account | models.Problem] | Response:
        return self.model(principal, principal)

    @override
    async def set_goals(
        self, *, principal: Account, body: models.Goals
    ) -> models.Account | HTTPResult[models.Account | models.Problem | models.Fault] | Response:
        changed = await self.use_cases.set_goals(principal, [skill.root for skill in body.goals])
        if isinstance(changed, Rejected):
            return refused(changed.code)
        return self.model(changed, principal)

    @override
    async def set_theme(
        self, *, principal: Account, body: models.ThemeChoice
    ) -> models.Account | HTTPResult[models.Account | models.Problem | models.Fault] | Response:
        if sets_null(body):
            return refused("request_malformed")
        theme = None if body.theme is None else body.theme.root
        changed = await self.themes.choose(principal, theme)
        if isinstance(changed, Rejected):
            return refused(changed.code)
        return self.model(changed, principal)

    @override
    async def list_themes(
        self, *, principal: Account
    ) -> models.ThemeList | HTTPResult[models.ThemeList | models.Problem | models.Fault] | Response:
        return themes_model(await self.themes.of_account(principal))

    @override
    async def buy_theme(
        self, *, principal: Account, body: models.ThemePurchase
    ) -> models.ThemeList | HTTPResult[models.ThemeList | models.Problem | models.Fault] | Response:
        bought = await self.themes.buy(principal, body.theme.root, body.price)
        if isinstance(bought, Rejected):
            return refused(bought.code)
        return themes_model(bought)

    @override
    async def list_accounts(
        self, *, principal: Account
    ) -> (
        models.AccountList
        | HTTPResult[models.AccountList | models.Problem | models.Fault]
        | Response
    ):
        household = await self.use_cases.household(principal)
        if isinstance(household, Rejected):
            return refused(household.code)
        return models.AccountList(
            accounts=[self.model(account, principal) for account in household]
        )

    @override
    async def set_book_languages(
        self, *, principal: Account, accountId: UUID, body: models.BookLanguages
    ) -> models.Account | HTTPResult[models.Account | models.Problem | models.Fault] | Response:
        changed = await self.use_cases.set_book_languages(
            principal, AccountId(accountId), body.bookLanguages
        )
        if isinstance(changed, Rejected):
            return refused(changed.code)
        return self.model(changed, principal)

    @override
    async def set_app_language(
        self, *, principal: Account, accountId: UUID, body: models.AppLanguage
    ) -> models.Account | HTTPResult[models.Account | models.Problem | models.Fault] | Response:
        if sets_null(body):
            return refused("request_malformed")
        changed = await self.use_cases.set_app_language(
            principal, AccountId(accountId), body.appLanguage
        )
        if isinstance(changed, Rejected):
            return refused(changed.code)
        return self.model(changed, principal)

    @override
    async def set_tier(
        self, *, principal: Account, accountId: UUID, body: models.TierSettings
    ) -> models.Account | HTTPResult[models.Account | models.Problem | models.Fault] | Response:
        if sets_null(body):
            return refused("request_malformed")
        given = None if body.givenTier is None else body.givenTier.root
        changed = await self.use_cases.set_tier(
            principal, AccountId(accountId), body.birthDate, given
        )
        if isinstance(changed, Rejected):
            return refused(changed.code)
        return self.model(changed, principal)
