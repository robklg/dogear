from contextlib import AbstractAsyncContextManager
from typing import override

import pytest

from dogear_adapters.fakes import MemoryDatabase
from dogear_application.ports import Database, UnitOfWork
from dogear_application.system import SystemUseCases
from dogear_domain.rejection import Rejected


class SilentDatabase(Database):
    """A database that gives no answer."""

    @override
    def begin(self) -> AbstractAsyncContextManager[UnitOfWork]:
        raise ConnectionError

    @override
    async def reachable(self) -> bool:
        return False


async def test_the_core_server_is_ready_while_its_database_answers() -> None:
    assert await SystemUseCases(MemoryDatabase()).readiness() is None


@pytest.mark.requirement("SYS-001")
async def test_the_core_server_is_not_ready_while_its_database_gives_no_answer() -> None:
    readiness = await SystemUseCases(SilentDatabase()).readiness()

    assert readiness == Rejected("database_unreachable")
