import hashlib

import pytest

from app.core.config import Environment, Settings
from app.integrations import leaked_passwords
from app.integrations.leaked_passwords import _parse, is_leaked

SUFFIX = hashlib.sha1(b"password1234", usedforsecurity=False).hexdigest().upper()[5:]


def test_a_listed_suffix_is_leaked() -> None:
    assert _parse(f"00000000000000000000000000000000000:3\r\n{SUFFIX}:42\r\n", SUFFIX)


def test_padding_and_other_suffixes_are_not() -> None:
    assert not _parse(f"{SUFFIX}:0\r\nABCDEF0123456789ABCDEF0123456789ABC:7", SUFFIX)


async def test_an_unreachable_service_accepts_the_password(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr(leaked_passwords, "RANGE_URL", "http://127.0.0.1:9/range/")

    assert await is_leaked("password1234") is False


@pytest.mark.parametrize(
    ("environment", "setting", "expected"),
    [
        ("local", None, False),
        ("test", None, False),
        ("production", None, True),
        ("local", True, True),
    ],
)
def test_the_check_is_on_when_deployed(
    environment: str, setting: bool | None, *, expected: bool
) -> None:
    values = Settings.model_construct(
        environment=Environment(environment), check_leaked_passwords=setting
    )
    assert values.checks_leaked_passwords is expected
