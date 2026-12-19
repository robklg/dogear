import pytest

from dogear_adapters.passwords import Argon2Hasher
from dogear_application.ports import PasswordHash


@pytest.mark.requirement("ACC-003")
async def test_a_password_is_stored_as_an_argon2id_hash() -> None:
    hasher = Argon2Hasher()

    password_hash = await hasher.hash("open sesame")

    assert password_hash.startswith("$argon2id$")
    assert "open sesame" not in password_hash


@pytest.mark.requirement("ACC-003")
async def test_only_the_hashed_password_verifies() -> None:
    hasher = Argon2Hasher()
    password_hash = await hasher.hash("open sesame")

    assert await hasher.verify("open sesame", password_hash)
    assert not await hasher.verify("open says me", password_hash)


async def test_a_value_that_is_no_hash_verifies_nothing() -> None:
    assert not await Argon2Hasher().verify("open sesame", PasswordHash("not a hash"))
