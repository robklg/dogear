"""Password hashing with Argon2id."""

import asyncio
from typing import override

from argon2 import PasswordHasher as Argon2
from argon2.exceptions import InvalidHashError, VerificationError, VerifyMismatchError

from dogear_application.ports import PasswordHash, PasswordHasher
from dogear_logs.events import get_logger

logger = get_logger(__name__)


class Argon2Hasher(PasswordHasher):
    """Hashing takes tens of milliseconds by design, so it runs on a worker thread."""

    def __init__(self) -> None:
        self._argon2: Argon2 = Argon2()

    @override
    async def hash(self, password: str) -> PasswordHash:
        return PasswordHash(await asyncio.to_thread(self._argon2.hash, password))

    @override
    async def verify(self, password: str, password_hash: PasswordHash) -> bool:
        return await asyncio.to_thread(self._matches, password, password_hash)

    def _matches(self, password: str, password_hash: PasswordHash) -> bool:
        try:
            return self._argon2.verify(password_hash, password)
        except VerifyMismatchError:
            return False
        except VerificationError, InvalidHashError:
            # The stored value cannot be read as a hash. The answer stays the one
            # to wrong credentials, so it does not say that the account exists.
            logger.exception("password_hash_unreadable")
            return False
