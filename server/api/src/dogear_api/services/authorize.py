"""Which account makes a request."""

from dataclasses import dataclass

from fastapi import HTTPException

from dogear_api.server import Credentials, RequirementSets
from dogear_api.services.problems import UNAUTHORIZED
from dogear_application.accounts import AccountUseCases
from dogear_domain.accounts import Account

# The name of the security scheme in the HTTP contract.
SECURITY_SCHEME = "signIn"


@dataclass(frozen=True, slots=True)
class Authorizer:
    """Turns the sign-in cookie of a request into the account that is signed in."""

    use_cases: AccountUseCases

    async def __call__(self, _: RequirementSets, credentials: Credentials) -> Account:
        token = credentials.get(SECURITY_SCHEME)
        account = await self.use_cases.signed_in_account(token) if isinstance(token, str) else None
        if account is None:
            raise HTTPException(status_code=UNAUTHORIZED)
        return account
