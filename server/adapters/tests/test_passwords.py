import logging

import pytest

from dogear_adapters.passwords import Argon2Hasher
from dogear_application.ports import PasswordHash
from dogear_logs.lines import JsonLines, line_of

LOGGER = "dogear_adapters.passwords"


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


@pytest.mark.requirement("ACC-001")
async def test_a_stored_value_that_is_no_hash_is_a_fault_and_signs_nobody_in(
    caplog: pytest.LogCaptureFixture,
) -> None:
    verified = await Argon2Hasher().verify("open sesame", PasswordHash("not a hash"))

    assert not verified
    (record,) = [record for record in caplog.records if record.name == LOGGER]
    assert line_of(record)["event"] == "password_hash_unreadable"
    assert line_of(record)["level"] == "error"
    assert '"class": "argon2.exceptions.InvalidHashError"' in JsonLines().format(record)
    assert "open sesame" not in JsonLines().format(record)


async def test_a_password_that_does_not_match_writes_no_log_line(
    caplog: pytest.LogCaptureFixture,
) -> None:
    hasher = Argon2Hasher()
    password_hash = await hasher.hash("open sesame")

    with caplog.at_level(logging.DEBUG):
        _ = await hasher.verify("open says me", password_hash)

    assert [record for record in caplog.records if record.name == LOGGER] == []
