"""What every implementation of the storage of theme purchases does."""

from datetime import UTC, datetime, timedelta
from uuid import UUID

import pytest
from sqlalchemy.exc import IntegrityError

from dogear_adapters.fakes import MemoryDatabase
from dogear_adapters.postgres.storage import PostgresDatabase
from dogear_application.ports import Database, PasswordHash
from dogear_domain.accounts import Account, AccountName, ThemePurchase
from dogear_domain.identifiers import AccountId

NOW = datetime(2026, 3, 14, 16, 0, tzinfo=UTC)
ACCOUNT = Account(id=AccountId(UUID(int=1)), name=AccountName("Bookworm"), role="reader")
OTHER = Account(id=AccountId(UUID(int=3)), name=AccountName("Owl"), role="reader")
MEADOW = ThemePurchase(ACCOUNT.id, "meadow", 700, NOW + timedelta(days=1))
# Bought first, so the order of the moments is not that of the names.
STRAWBERRY = ThemePurchase(ACCOUNT.id, "strawberry", 2100, NOW)


async def store_accounts(database: Database) -> None:
    async with database.begin() as work:
        for account in (ACCOUNT, OTHER):
            assert await work.accounts.add(account, PasswordHash("a hash"))


async def add_together(database: Database, *purchases: ThemePurchase) -> None:
    """Add the purchases in one unit of work."""
    async with database.begin() as work:
        for purchase in purchases:
            await work.purchases.add(purchase)


class PurchaseContract:
    """The tests. A subclass supplies the ``database`` fixture."""

    @pytest.mark.requirement("THEME-001")
    async def test_a_purchase_is_read_back_with_its_price_and_moment(
        self, database: Database
    ) -> None:
        await store_accounts(database)
        async with database.begin() as work:
            await work.purchases.hold(ACCOUNT.id)
            await work.purchases.add(MEADOW)
            await work.purchases.add(STRAWBERRY)

        async with database.begin() as work:
            found = await work.purchases.of_account(ACCOUNT.id)
            of_other = await work.purchases.of_account(OTHER.id)

        assert list(found) == [STRAWBERRY, MEADOW]
        assert list(of_other) == []

    @pytest.mark.requirement("THEME-001")
    async def test_a_second_purchase_of_a_theme_fails_and_stores_nothing(
        self, database: Database
    ) -> None:
        await store_accounts(database)
        async with database.begin() as work:
            await work.purchases.add(MEADOW)

        with pytest.raises((IntegrityError, ValueError)):
            await add_together(database, STRAWBERRY, ThemePurchase(ACCOUNT.id, "meadow", 1, NOW))

        async with database.begin() as work:
            assert list(await work.purchases.of_account(ACCOUNT.id)) == [MEADOW]


class TestMemoryPurchases(PurchaseContract):
    @pytest.fixture
    def database(self) -> Database:
        return MemoryDatabase()


class TestPostgresPurchases(PurchaseContract):
    @pytest.fixture
    def database(self, postgres: PostgresDatabase) -> Database:
        return postgres
